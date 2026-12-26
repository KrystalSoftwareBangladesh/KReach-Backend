from django.db import transaction

from drf_spectacular.utils import extend_schema, OpenApiParameter
from rest_framework import mixins
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from brand_api.models import Channel, Role
from campaign_api.models import Campaign
from campaign_api.serializers import (
    AudienceSerializer,
    CampaignSerializer,
    SendSerializer,
    SentSerializer,
)
from campaign_api.services import audience, lifecycle
from KReachBackend.core.brand_scope import BrandScopedViewSet


@extend_schema(tags=["campaigns"])
class CampaignViewSet(
        mixins.ListModelMixin, mixins.RetrieveModelMixin,
        mixins.CreateModelMixin, mixins.UpdateModelMixin,
        mixins.DestroyModelMixin, BrandScopedViewSet):
    queryset = Campaign.objects.select_related(
        "brand", "sender").prefetch_related("lists", "contacts")
    serializer_class = CampaignSerializer
    http_method_names = [
        "get", "post", "patch", "delete", "head", "options"]
    required_roles = {
        "list": Role.VIEWER,
        "retrieve": Role.VIEWER,
        "audience": Role.VIEWER,
        "create": Role.EDITOR,
        "partial_update": Role.EDITOR,
        "destroy": Role.EDITOR,
        "send": Role.SENDER,
        "cancel": Role.SENDER,
    }

    def filter_queryset(self, queryset):
        if self.action != "list":
            return queryset
        params = self.request.query_params
        if params.get("channel") in Channel.values:
            queryset = queryset.filter(channel=params["channel"])
        if params.get("status"):
            wanted = params["status"].split(",")
            if set(wanted) - set(Campaign.Status.values):
                raise ValidationError({"status": ["Unknown status."]})
            queryset = queryset.filter(status__in=wanted)
        search = params.get("search", "").strip()
        if search:
            queryset = queryset.filter(name__icontains=search)
        return queryset

    @extend_schema(parameters=[
        OpenApiParameter("channel", str, enum=Channel.values),
        OpenApiParameter("status", str, description="Comma separated."),
        OpenApiParameter("search", str)])
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    def perform_create(self, serializer):
        serializer.save(
            brand=self.brand, created_by=self.request.user,
            updated_by=self.request.user)

    def _locked_for_change(self):
        """The row stays locked, so the dispatcher cannot start it now."""
        campaign = Campaign.objects.select_for_update().get(
            pk=self.get_object().pk)
        if campaign.status not in Campaign.EDITABLE:
            raise ValidationError(
                {"non_field_errors": ["This campaign has already started."]})
        # Changing what is about to be sent is a sender's job.
        if campaign.status == Campaign.Status.SCHEDULED:
            if self.brand_role < Role.SENDER:
                raise PermissionDenied()
        return campaign

    @transaction.atomic
    def partial_update(self, request, *args, **kwargs):
        serializer = self.get_serializer(
            self._locked_for_change(), data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save(updated_by=request.user)
        return Response(self.get_serializer(self.get_object()).data)

    @transaction.atomic
    def perform_destroy(self, instance):
        campaign = self._locked_for_change()
        if campaign.status != Campaign.Status.DRAFT:
            raise ValidationError(
                {"non_field_errors": ["Cancel a scheduled campaign."]})
        campaign.delete()

    @extend_schema(responses=AudienceSerializer)
    @action(detail=True, methods=["get"])
    def audience(self, request, **kwargs):
        return Response(audience.summarise(self.get_object()))

    @extend_schema(request=SendSerializer, responses=SentSerializer)
    @action(detail=True, methods=["post"])
    def send(self, request, **kwargs):
        serializer = SendSerializer(data=request.data, zone=self.brand.zone)
        serializer.is_valid(raise_exception=True)
        campaign, warning = lifecycle.send(
            self.get_object(),
            at=serializer.validated_data.get("scheduled_at"),
            by=request.user)
        return Response({
            "campaign": self.get_serializer(campaign).data,
            "warning": warning})

    @extend_schema(request=None, responses=CampaignSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request, **kwargs):
        campaign = lifecycle.cancel(self.get_object(), by=request.user)
        return Response(self.get_serializer(campaign).data)
