from drf_spectacular.utils import extend_schema, OpenApiParameter
from rest_framework.response import Response

from brand_api.models import Role
from campaign_api.serializers.summary import SummarySerializer
from campaign_api.services.summary import summarise
from KReachBackend.core.brand_scope import BrandScopedViewSet
from message_api.services.periods import PERIODS


@extend_schema(tags=["summary"])
class SummaryViewSet(BrandScopedViewSet):
    required_roles = {"list": Role.VIEWER}
    pagination_class = None
    serializer_class = SummarySerializer

    def get_queryset(self):
        return None

    @extend_schema(
        parameters=[OpenApiParameter("period", str, enum=PERIODS)],
        responses=SummarySerializer)
    def list(self, request, **kwargs):
        return Response(summarise(
            self.brand, request.query_params.get("period", "7d")))
