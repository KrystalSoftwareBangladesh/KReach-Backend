from django.urls import include, path

urlpatterns = [
    path("", include("brand_api.urls.v1")),
]
