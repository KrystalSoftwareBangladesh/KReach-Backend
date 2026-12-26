from django.urls import path

from rest_framework.routers import SimpleRouter

from message_api.views import v1
from message_api.views.v1.unsubscribe import UnsubscribeView

router = SimpleRouter()
router.register(
    r"brands/(?P<brand_id>\d+)/messages", v1.MessageViewSet,
    basename="brand-message")

urlpatterns = router.urls + [
    path("public/unsubscribe/<str:token>/", UnsubscribeView.as_view(),
         name="public-unsubscribe"),
]
