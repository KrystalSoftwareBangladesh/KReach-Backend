from django.db import transaction

from rest_framework.exceptions import NotFound, ValidationError

from account_api.models import User
from brand_api.models import Brand, BrandMembership, Role

LAST_ADMIN = "A brand must keep at least one admin. Add another first."


def _lock(brand):
    """Member changes of one brand happen one at a time."""
    Brand.objects.select_for_update().get(pk=brand.pk)


def _current(membership):
    """Re-read under the lock: someone else may have changed it."""
    current = BrandMembership.objects.select_related("user").filter(
        pk=membership.pk).first()
    if current is None:
        raise NotFound()
    return current


def _ensure_another_admin(membership):
    others = BrandMembership.objects.filter(
        brand=membership.brand_id, role=Role.ADMIN).exclude(pk=membership.pk)
    if not others.exists():
        raise ValidationError({"role": [LAST_ADMIN]})


@transaction.atomic
def add_member(*, brand, email, role, by):
    _lock(brand)
    user = User.objects.filter(
        email__iexact=email.strip(), is_active=True).first()
    if user is None:
        raise ValidationError({"email": [
            "No active account has this email. A superuser creates "
            "accounts."]})
    if BrandMembership.objects.filter(brand=brand, user=user).exists():
        raise ValidationError({"email": ["This person is already a member."]})
    return BrandMembership.objects.create(
        brand=brand, user=user, role=role, created_by=by, updated_by=by)


@transaction.atomic
def change_role(*, membership, role, by):
    _lock(membership.brand)
    membership = _current(membership)
    if membership.role == Role.ADMIN and role != Role.ADMIN:
        _ensure_another_admin(membership)
    membership.role = role
    membership.updated_by = by
    membership.save(update_fields=["role", "updated_by", "updated_at"])
    return membership


@transaction.atomic
def remove_member(*, membership):
    _lock(membership.brand)
    membership = _current(membership)
    if membership.role == Role.ADMIN:
        _ensure_another_admin(membership)
    membership.delete()
