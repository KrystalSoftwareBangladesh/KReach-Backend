from drf_spectacular.utils import extend_schema, OpenApiParameter
from rest_framework import mixins
from rest_framework.decorators import action
from rest_framework.response import Response

from brand_api.models import Channel, Role
from contact_api.models import Suppression
from contact_api.serializers import (
    SuppressionAddResultSerializer,
    SuppressionAddSerializer,
    SuppressionRemoveSerializer,
    SuppressionSerializer,
)
from contact_api.services import suppression as service
from contact_api.services.tables import read_rows
from KReachBackend.core.brand_scope import BrandScopedViewSet


@extend_schema(tags=["do not message"])
class SuppressionViewSet(
        mixins.ListModelMixin, mixins.RetrieveModelMixin,
        BrandScopedViewSet):
    queryset = Suppression.objects.all()
    serializer_class = SuppressionSerializer
    required_roles = {
        "list": Role.VIEWER,
        "retrieve": Role.VIEWER,
        "create": Role.EDITOR,
        "remove": Role.ADMIN,
    }

    def filter_queryset(self, queryset):
        params = self.request.query_params
        if self.action == "list":
            queryset = queryset.filter(
                removed_at__isnull=params.get("removed") != "true")
        if params.get("channel") in Channel.values:
            queryset = queryset.filter(channel=params["channel"])
        search = params.get("search", "").strip()
        if search:
            queryset = queryset.filter(address__icontains=search)
        return queryset

    @extend_schema(parameters=[
        OpenApiParameter("search", str),
        OpenApiParameter("channel", str, enum=Channel.values),
        OpenApiParameter("removed", bool)])
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @extend_schema(
        request=SuppressionAddSerializer,
        responses=SuppressionAddResultSerializer)
    def create(self, request, **kwargs):
        serializer = SuppressionAddSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if data.get("file"):
            rows = read_rows(file=data["file"])
        else:
            rows = [
                (line, text.replace(";", ",").replace("\t", ",").split(","))
                for line, text in enumerate(
                    data["addresses"].splitlines(), start=1)]
            rows = [(line, [c.strip() for c in cells])
                    for line, cells in rows]
        return Response(service.add_entries(
            brand=self.brand, rows=rows, note=data["note"],
            by=request.user, add_leading_zero=data["add_leading_zero"]))

    @extend_schema(
        request=SuppressionRemoveSerializer, responses=SuppressionSerializer)
    @action(detail=True, methods=["post"])
    def remove(self, request, **kwargs):
        serializer = SuppressionRemoveSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        entry = service.remove_entry(
            entry=self.get_object(), by=request.user,
            **serializer.validated_data)
        return Response(SuppressionSerializer(entry).data)
