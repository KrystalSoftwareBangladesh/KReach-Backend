from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from brand_api.models import Role, SenderAccount
from brand_api.providers import PROVIDERS
from brand_api.serializers import (
    ProviderSerializer,
    SenderAccountCreateSerializer,
    SenderAccountSerializer,
    SenderAccountSummarySerializer,
    SenderAccountUpdateSerializer,
)
from brand_api.services import sender_account as service
from KReachBackend.core.brand_scope import BrandScopedViewSet


@extend_schema(tags=["sender accounts"])
class SenderAccountViewSet(
        mixins.ListModelMixin, mixins.RetrieveModelMixin,
        BrandScopedViewSet):
    queryset = SenderAccount.objects.filter(deleted_at__isnull=True)
    serializer_class = SenderAccountSerializer
    required_roles = {
        "list": Role.VIEWER,
        "retrieve": Role.VIEWER,
        "create": Role.ADMIN,
        "partial_update": Role.ADMIN,
        "destroy": Role.ADMIN,
    }

    def get_serializer_class(self):
        role = getattr(self, "brand_role", Role.ADMIN)
        if role >= Role.ADMIN:
            return SenderAccountSerializer
        return SenderAccountSummarySerializer

    @extend_schema(
        request=SenderAccountCreateSerializer,
        responses={201: SenderAccountSerializer})
    def create(self, request, **kwargs):
        serializer = SenderAccountCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        account = service.create_account(
            brand=self.brand, data=serializer.validated_data,
            by=request.user)
        return Response(
            SenderAccountSerializer(account).data,
            status=status.HTTP_201_CREATED)

    @extend_schema(
        request=SenderAccountUpdateSerializer,
        responses=SenderAccountSerializer)
    def partial_update(self, request, **kwargs):
        account = self.get_object()
        serializer = SenderAccountUpdateSerializer(
            data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        account = service.update_account(
            account=account, data=serializer.validated_data, by=request.user)
        return Response(SenderAccountSerializer(account).data)

    @extend_schema(responses={204: None})
    def destroy(self, request, **kwargs):
        sender = self.get_object()
        if sender.campaigns.filter(
                status__in=("draft", "scheduled", "sending")).exists():
            raise ValidationError({"non_field_errors": [
                "An unfinished campaign uses this sender."]})
        sender.soft_delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema(tags=["sender accounts"])
class ProviderListView(APIView):
    """What each provider needs, so the web app can draw its form."""

    @extend_schema(responses=ProviderSerializer(many=True))
    def get(self, request):
        return Response(ProviderSerializer(PROVIDERS, many=True).data)
