from rest_framework.routers import SimpleRouter

from campaign_api.views import v1
from campaign_api.views.v1.summary import SummaryViewSet

router = SimpleRouter()
router.register(
    r"brands/(?P<brand_id>\d+)/campaigns", v1.CampaignViewSet,
    basename="brand-campaign")

router.register(
    r"brands/(?P<brand_id>\d+)/summary", SummaryViewSet,
    basename="brand-summary")

urlpatterns = router.urls
