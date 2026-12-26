from django.conf import settings
from django.contrib import admin
from django.urls import include, path

from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from KReachBackend.health import health

urlpatterns = [
    path("admin/", admin.site.urls),
    path("health/", health, name="health"),
    path("api/v1/", include("KReachBackend.all_urls")),
]

if settings.DEBUG:
    urlpatterns += [
        path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
        path("api/docs/",
             SpectacularSwaggerView.as_view(url_name="schema")),
    ]

handler404 = "KReachBackend.core.exceptions.not_found"
handler500 = "KReachBackend.core.exceptions.server_error"
