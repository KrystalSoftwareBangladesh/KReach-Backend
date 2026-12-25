from django.urls import include, path

urlpatterns = [
    path("", include("account_api.urls.v1")),
]
