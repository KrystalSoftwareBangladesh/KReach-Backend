from django.urls import path

from account_api.views import v1

urlpatterns = [
    path("login/", v1.LoginView.as_view(), name="login"),
    path("refresh/", v1.RefreshView.as_view(), name="refresh"),
    path("logout/", v1.LogoutView.as_view(), name="logout"),
    path("me/", v1.MeView.as_view(), name="me"),
]
