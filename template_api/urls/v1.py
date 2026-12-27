from rest_framework.routers import SimpleRouter

from template_api.views import v1

router = SimpleRouter()
router.register(
    r"brands/(?P<brand_id>\d+)/templates", v1.TemplateViewSet,
    basename="brand-template")

urlpatterns = router.urls
