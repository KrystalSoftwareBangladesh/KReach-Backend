from rest_framework.routers import SimpleRouter

from contact_api.views import v1

router = SimpleRouter()
brand = r"brands/(?P<brand_id>\d+)"
router.register(
    f"{brand}/contacts", v1.ContactViewSet, basename="brand-contact")
router.register(
    f"{brand}/contact-lists", v1.ContactListViewSet,
    basename="brand-contact-list")
router.register(
    f"{brand}/suppressions", v1.SuppressionViewSet,
    basename="brand-suppression")

urlpatterns = router.urls
