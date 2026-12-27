from django.urls import include, path

urlpatterns = [
    path("", include("message_api.urls.v1")),
]
