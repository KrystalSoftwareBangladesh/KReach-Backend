from django.urls import include, path

urlpatterns = [
    path("", include("contact_api.urls.v1")),
]
