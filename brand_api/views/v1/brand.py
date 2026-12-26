from django.db.models import OuterRef, Subquery

from drf_spectacular.utils import extend_schema
from rest_framework import mixins
from rest_framework.decorators import action
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response
from rest_framework.viewsets import GenericViewSet

from brand_api.models import Brand, BrandMembership
from brand_api.serializers import BrandSerializer


class SuperuserOnly(BasePermission):
    def has_permission(self, request, view):
        # Actions on one brand are checked after it is found, so someone
        # who cannot see the brand gets 404.
        return view.detail or request.user.is_superuser

    def has_object_permission(self, request, view, obj):
        return request.user.is_superuser


@extend_schema(tags=["brands"])
class BrandViewSet(
        mixins.ListModelMixin, mixins.CreateModelMixin,
        mixins.RetrieveModelMixin, mixins.UpdateModelMixin,
        GenericViewSet):
    serializer_class = BrandSerializer
    http_method_names = ["get", "post", "patch", "head", "options"]
    lookup_value_regex = r"\d+"

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [IsAuthenticated()]
        return [IsAuthenticated(), SuperuserOnly()]

    def get_queryset(self):
        user = self.request.user
        if getattr(self, "swagger_fake_view", False):
            return Brand.objects.none()
        if user.is_superuser:
            return Brand.objects.all()
        own_role = BrandMembership.objects.filter(
            brand=OuterRef("pk"), user=user).values("role")
        return Brand.objects.annotate(own_role=Subquery(own_role)).filter(
            own_role__isnull=False, is_active=True)

    def perform_create(self, serializer):
        serializer.save(
            created_by=self.request.user, updated_by=self.request.user)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)

    @extend_schema(request=None, responses=BrandSerializer)
    @action(detail=True, methods=["post"])
    def deactivate(self, request, pk=None):
        brand = self.get_object()
        brand.soft_delete()
        return Response(self.get_serializer(brand).data)

    @extend_schema(request=None, responses=BrandSerializer)
    @action(detail=True, methods=["post"])
    def restore(self, request, pk=None):
        brand = self.get_object()
        brand.restore()
        return Response(self.get_serializer(brand).data)
