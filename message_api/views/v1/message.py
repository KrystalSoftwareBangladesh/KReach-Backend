from drf_spectacular.utils import extend_schema, OpenApiParameter
from rest_framework import mixins, status
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from brand_api.models import Channel, Role, SenderAccount
from KReachBackend.core.brand_scope import BrandScopedViewSet
from message_api.models import Message
from message_api.providers import get_provider, SendError
from message_api.serializers import (
    DeliverySerializer,
    MessageDetailSerializer,
    MessageSerializer,
    TestSendSerializer,
)
from message_api.services.periods import period_start, PERIODS
from message_api.services.testing import send_test


@extend_schema(tags=["messages"])
class MessageViewSet(
        mixins.ListModelMixin, mixins.RetrieveModelMixin,
        BrandScopedViewSet):
    queryset = Message.objects.select_related(
        "brand", "sender", "campaign")
    serializer_class = MessageSerializer
    required_roles = {
        "list": Role.VIEWER,
        "retrieve": Role.VIEWER,
        "test": Role.SENDER,
        "delivery": Role.SENDER,
    }

    def get_serializer_class(self):
        if self.action == "retrieve":
            return MessageDetailSerializer
        return MessageSerializer

    def filter_queryset(self, queryset):
        if self.action != "list":
            return queryset
        params = self.request.query_params
        if params.get("channel") in Channel.values:
            queryset = queryset.filter(channel=params["channel"])
        if params.get("status"):
            wanted = params["status"].split(",")
            if set(wanted) - set(Message.Status.values):
                raise ValidationError({"status": ["Unknown status."]})
            queryset = queryset.filter(status__in=wanted)
        if params.get("campaign", "").isdigit():
            queryset = queryset.filter(campaign=params["campaign"])
        search = params.get("search", "").strip()
        if search:
            queryset = queryset.filter(address__icontains=search)
        start = period_start(self.brand, params.get("period", "all"))
        if start:
            queryset = queryset.filter(created_at__gte=start)
        return queryset

    @extend_schema(parameters=[
        OpenApiParameter("channel", str, enum=Channel.values),
        OpenApiParameter("status", str, description="Comma separated."),
        OpenApiParameter("search", str),
        OpenApiParameter("campaign", int),
        OpenApiParameter("period", str, enum=PERIODS)])
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @extend_schema(
        request=TestSendSerializer,
        responses={201: MessageDetailSerializer})
    @action(detail=False, methods=["post"])
    def test(self, request, **kwargs):
        serializer = TestSendSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        sender = SenderAccount.objects.filter(
            brand=self.brand, pk=data.pop("sender_id"),
            deleted_at__isnull=True).first()
        if sender is None:
            raise ValidationError({"sender_id": ["No such sender."]})
        message = send_test(
            brand=self.brand, sender=sender, by=request.user, **data)
        return Response(
            MessageDetailSerializer(message).data,
            status=status.HTTP_201_CREATED)

    @extend_schema(request=None, responses=DeliverySerializer)
    @action(detail=True, methods=["post"])
    def delivery(self, request, **kwargs):
        message = self.get_object()
        if not message.provider_message_id:
            raise ValidationError(
                {"non_field_errors": ["This message was not accepted yet."]})
        try:
            report = get_provider(message.sender).delivery_status(
                message.provider_message_id)
        except SendError as error:
            raise ValidationError({"non_field_errors": [str(error)]})
        return Response({"report": report})
