from rest_framework.routers import SimpleRouter

from campaign_api.views import v1

router = SimpleRouter()
router.register(
    r"brands/(?P<brand_id>\d+)/campaigns", v1.CampaignViewSet,
    basename="brand-campaign")

urlpatterns = router.urls
