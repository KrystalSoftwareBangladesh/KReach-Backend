from django.urls import include, path

urlpatterns = [
    path("", include("campaign_api.urls.v1")),
]
