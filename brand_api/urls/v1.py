from django.urls import path

from rest_framework.routers import SimpleRouter

from brand_api.views import v1

router = SimpleRouter()
router.register("brands", v1.BrandViewSet, basename="brand")
router.register(
    r"brands/(?P<brand_id>\d+)/members", v1.MemberViewSet,
    basename="brand-member")
router.register(
    r"brands/(?P<brand_id>\d+)/sender-accounts", v1.SenderAccountViewSet,
    basename="brand-sender-account")

urlpatterns = [
    path("sender-providers/", v1.ProviderListView.as_view(),
         name="sender-providers"),
] + router.urls
