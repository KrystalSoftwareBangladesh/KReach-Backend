from drf_spectacular.utils import extend_schema, OpenApiParameter
from rest_framework import mixins
from rest_framework.decorators import action
from rest_framework.response import Response

from brand_api.models import Channel, Role
from KReachBackend.core.brand_scope import BrandScopedViewSet
from template_api.models import Template
from template_api.serializers import (
    PreviewResultSerializer,
    PreviewSerializer,
    TemplateSerializer,
)
from template_api.services import content, sms


@extend_schema(tags=["templates"])
class TemplateViewSet(
        mixins.ListModelMixin, mixins.RetrieveModelMixin,
        mixins.CreateModelMixin, mixins.UpdateModelMixin,
        mixins.DestroyModelMixin, BrandScopedViewSet):
    queryset = Template.objects.filter(deleted_at__isnull=True)
    serializer_class = TemplateSerializer
    http_method_names = [
        "get", "post", "patch", "delete", "head", "options"]
    required_roles = {
        "list": Role.VIEWER,
        "retrieve": Role.VIEWER,
        "preview": Role.VIEWER,
        "create": Role.EDITOR,
        "partial_update": Role.EDITOR,
        "destroy": Role.EDITOR,
    }

    def filter_queryset(self, queryset):
        params = self.request.query_params
        if params.get("channel") in Channel.values:
            queryset = queryset.filter(channel=params["channel"])
        search = params.get("search", "").strip()
        if search:
            queryset = queryset.filter(name__icontains=search)
        return queryset

    @extend_schema(parameters=[
        OpenApiParameter("channel", str, enum=Channel.values),
        OpenApiParameter("search", str)])
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    def perform_create(self, serializer):
        serializer.save(
            brand=self.brand, created_by=self.request.user,
            updated_by=self.request.user)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)

    def perform_destroy(self, instance):
        instance.soft_delete()

    @extend_schema(
        request=PreviewSerializer, responses=PreviewResultSerializer)
    @action(detail=False, methods=["post"])
    def preview(self, request, **kwargs):
        serializer = PreviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        channel = data["channel"]
        subject, body = content.clean_content(
            channel, data["subject"], data["body"])
        subject, body = content.render(
            channel, subject, body, name=data["sample_name"],
            brand=self.brand)
        counts = (
            sms.describe(body) if channel == Channel.SMS
            else {"characters": len(body), "encoding": "", "parts": 1})
        return Response({"subject": subject, "body": body, **counts})
