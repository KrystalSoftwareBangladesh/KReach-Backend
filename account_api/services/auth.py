"""Sign-in, token rotation and sign-out."""
import time

from django.conf import settings
from django.contrib.auth import authenticate
from django.core.cache import cache
from django.db import transaction

from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.token_blacklist.models import (
    BlacklistedToken,
    OutstandingToken,
)
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.utils import get_md5_hash_password

from account_api.models import User

BAD_CREDENTIALS = "Email or password is incorrect."
SESSION_ENDED = "Your session has ended. Please sign in again."


class SignedRefreshToken(RefreshToken):
    """Checks signature and expiry; revocation is checked here instead."""

    def check_blacklist(self):
        pass


def sign_in(*, request, email, password):
    """Return (user, refresh token). Inactive accounts get the same error
    as a wrong password, so accounts cannot be probed."""
    user = authenticate(request, username=email, password=password)
    if user is None:
        raise AuthenticationFailed(BAD_CREDENTIALS)
    return user, RefreshToken.for_user(user)


def _decode(raw_token):
    if not raw_token:
        return None
    try:
        return SignedRefreshToken(raw_token)
    except TokenError:
        return None


def _locked(jti):
    """The stored token, locked so that uses of it happen one at a time."""
    # The model's default ordering joins the user, which cannot be locked.
    return OutstandingToken.objects.select_for_update().filter(
        jti=jti).order_by("id").first()


def _is_revoked(stored):
    return BlacklistedToken.objects.filter(token=stored).exists()


def _key(jti):
    return f"auth:rotated:{jti}"


def _take_back_successor(jti):
    """
    A just-rotated token may be used again for a few seconds, in case the
    browser never received its successor. Revoke that successor and return
    when the allowance ends. Refused if the successor was itself used, or
    revoked by signing out.
    """
    allowance = cache.get(_key(jti))
    if not allowance or time.time() >= allowance[1]:
        raise AuthenticationFailed(SESSION_ENDED)
    successor = _locked(allowance[0])
    if successor is None or _is_revoked(successor):
        raise AuthenticationFailed(SESSION_ENDED)
    BlacklistedToken.objects.create(token=successor)
    return allowance[1]


@transaction.atomic
def rotate(raw_token):
    """Exchange a refresh token for a new one."""
    old = _decode(raw_token)
    stored = old and _locked(old[api_settings.JTI_CLAIM])
    if stored is None:
        raise AuthenticationFailed(SESSION_ENDED)

    user = User.objects.filter(
        pk=old.get(api_settings.USER_ID_CLAIM), is_active=True).first()
    if user is None or old.get(api_settings.REVOKE_TOKEN_CLAIM) != (
            get_md5_hash_password(user.password)):
        raise AuthenticationFailed(SESSION_ENDED)

    jti = old[api_settings.JTI_CLAIM]
    if _is_revoked(stored):
        until = _take_back_successor(jti)
    else:
        BlacklistedToken.objects.create(token=stored)
        until = time.time() + settings.REFRESH_REUSE_SECONDS

    new = RefreshToken.for_user(user)
    remaining = until - time.time()
    if remaining > 0:
        cache.set(
            _key(jti), (new[api_settings.JTI_CLAIM], until), remaining)
    return user, new


@transaction.atomic
def sign_out(raw_token):
    token = _decode(raw_token)
    if token is None:
        return  # Missing or expired: nothing left to revoke.
    jti = token[api_settings.JTI_CLAIM]
    stored = _locked(jti)
    if stored is None:
        return
    BlacklistedToken.objects.get_or_create(token=stored)
    # Signing out with a just-rotated token also ends its successor.
    allowance = cache.get(_key(jti))
    if allowance:
        successor = _locked(allowance[0])
        if successor is not None:
            BlacklistedToken.objects.get_or_create(token=successor)
        cache.delete(_key(jti))
