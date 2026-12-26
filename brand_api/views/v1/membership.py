from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status
from rest_framework.response import Response

from brand_api.models import BrandMembership, Role
from brand_api.serializers import (
    MemberCreateSerializer,
    MemberRoleSerializer,
    MemberSerializer,
)
from brand_api.services import membership as service
from KReachBackend.core.brand_scope import BrandScopedViewSet


@extend_schema(tags=["members"])
class MemberViewSet(
        mixins.ListModelMixin, mixins.RetrieveModelMixin,
        BrandScopedViewSet):
    queryset = BrandMembership.objects.select_related("user")
    serializer_class = MemberSerializer
    required_roles = dict.fromkeys(
        ("list", "retrieve", "create", "partial_update", "destroy"),
        Role.ADMIN)

    @extend_schema(
        request=MemberCreateSerializer, responses={201: MemberSerializer})
    def create(self, request, **kwargs):
        serializer = MemberCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        member = service.add_member(
            brand=self.brand, by=request.user, **serializer.validated_data)
        return Response(
            MemberSerializer(member).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=MemberRoleSerializer, responses=MemberSerializer)
    def partial_update(self, request, **kwargs):
        member = self.get_object()
        serializer = MemberRoleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        member = service.change_role(
            membership=member, by=request.user, **serializer.validated_data)
        return Response(MemberSerializer(member).data)

    @extend_schema(responses={204: None})
    def destroy(self, request, **kwargs):
        service.remove_member(membership=self.get_object())
        return Response(status=status.HTTP_204_NO_CONTENT)
