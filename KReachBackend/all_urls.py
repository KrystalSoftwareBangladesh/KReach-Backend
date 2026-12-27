"""Every app's routes, mounted under /api/v1/."""
from django.urls import include, path

urlpatterns = [
    path("auth/", include("account_api.urls")),
    path("", include("brand_api.urls")),
    path("", include("contact_api.urls")),
    path("", include("template_api.urls")),
    path("", include("message_api.urls")),
    path("", include("campaign_api.urls")),
]
