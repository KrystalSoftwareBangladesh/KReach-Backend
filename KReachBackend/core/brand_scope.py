"""
Base classes for resources under /api/v1/brands/{brand_id}/.

A view declares the lowest role for each action in `required_roles`. An
action that is not declared is refused. Someone with no access to the brand
gets 404, so brand ids are not confirmed to them.
"""
from rest_framework.exceptions import NotFound
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.viewsets import GenericViewSet

from brand_api.models import Brand, BrandMembership, Role


class HasBrandRole(BasePermission):
    def has_permission(self, request, view):
        brand = Brand.objects.filter(pk=view.kwargs["brand_id"]).first()
        if brand is None:
            raise NotFound()

        if request.user.is_superuser:
            role = Role.ADMIN  # without being a member
        else:
            membership = BrandMembership.objects.filter(
                brand=brand, user=request.user).first()
            if membership is None or not brand.is_active:
                raise NotFound()
            role = membership.role

        view.brand, view.brand_role = brand, role
        required = view.required_roles.get(view.action)
        return required is not None and role >= required


class BrandScopedViewSet(GenericViewSet):
    permission_classes = [IsAuthenticated, HasBrandRole]
    required_roles = {}
    lookup_value_regex = r"\d+"

    def get_queryset(self):
        queryset = super().get_queryset()
        if getattr(self, "swagger_fake_view", False):
            return queryset.none()
        return queryset.filter(brand=self.brand)
