"""Sign-in, token rotation and sign-out."""
from django.contrib.auth import authenticate

from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.utils import get_md5_hash_password

from account_api.models import User

BAD_CREDENTIALS = "Email or password is incorrect."
SESSION_ENDED = "Your session has ended. Please sign in again."


def sign_in(*, request, email, password):
    """Return (user, refresh token). Inactive accounts get the same error
    as a wrong password, so accounts cannot be probed."""
    user = authenticate(request, username=email, password=password)
    if user is None:
        raise AuthenticationFailed(BAD_CREDENTIALS)
    return user, RefreshToken.for_user(user)


def rotate(raw_token):
    """Exchange a refresh token for a new one. Each token works once."""
    if not raw_token:
        raise AuthenticationFailed(SESSION_ENDED)
    try:
        old = RefreshToken(raw_token)
    except TokenError:
        raise AuthenticationFailed(SESSION_ENDED)

    user = User.objects.filter(
        pk=old.get(api_settings.USER_ID_CLAIM), is_active=True).first()
    if user is None or old.get(api_settings.REVOKE_TOKEN_CLAIM) != (
            get_md5_hash_password(user.password)):
        raise AuthenticationFailed(SESSION_ENDED)

    _, newly_blacklisted = old.blacklist()
    if not newly_blacklisted:  # another request used this token first
        raise AuthenticationFailed(SESSION_ENDED)
    return user, RefreshToken.for_user(user)


def sign_out(raw_token):
    if not raw_token:
        return
    try:
        RefreshToken(raw_token).blacklist()
    except TokenError:
        pass  # Expired or already used: nothing left to revoke.
