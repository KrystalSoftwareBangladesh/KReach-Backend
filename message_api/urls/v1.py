from rest_framework.routers import SimpleRouter

from message_api.views import v1

router = SimpleRouter()
router.register(
    r"brands/(?P<brand_id>\d+)/messages", v1.MessageViewSet,
    basename="brand-message")

urlpatterns = router.urls
