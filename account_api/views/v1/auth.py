from django.conf import settings

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from account_api.serializers import (
    LoginSerializer,
    SessionSerializer,
    TokenSerializer,
    UserSerializer,
)
from account_api.services import auth as auth_service


class LoginThrottle(AnonRateThrottle):
    scope = "login"

    def get_cache_key(self, request, view):
        # Count by address even if a token is sent with the request.
        return self.cache_format % {
            "scope": self.scope, "ident": self.get_ident(request)}


def _set_refresh_cookie(response, token):
    response.set_cookie(
        settings.REFRESH_COOKIE_NAME,
        str(token),
        max_age=int(token.lifetime.total_seconds()),
        path=settings.REFRESH_COOKIE_PATH,
        secure=settings.REFRESH_COOKIE_SECURE,
        httponly=True,
        samesite="Lax",
    )


def _clear_refresh_cookie(response):
    response.delete_cookie(
        settings.REFRESH_COOKIE_NAME,
        path=settings.REFRESH_COOKIE_PATH,
        samesite="Lax",
    )


class CookieAuthView(APIView):
    """
    Base for endpoints that read or set the refresh cookie. They take no
    access token, and refuse browser requests from other origins.
    """

    authentication_classes = []
    permission_classes = []

    def initial(self, request, *args, **kwargs):
        origin = request.headers.get("Origin")
        own = f"{request.scheme}://{request.get_host()}"
        if origin and origin != own and origin not in (
                settings.FRONTEND_ORIGINS):
            raise PermissionDenied("This origin is not allowed.")
        super().initial(request, *args, **kwargs)

    def get_authenticate_header(self, request):
        return "Bearer"  # keeps failed sign-in a 401, not a 403


@extend_schema(tags=["auth"])
class LoginView(CookieAuthView):
    throttle_classes = [LoginThrottle]

    @extend_schema(request=LoginSerializer, responses=SessionSerializer)
    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user, token = auth_service.sign_in(
            request=request, **serializer.validated_data)
        response = Response({
            "access": str(token.access_token),
            "user": UserSerializer(user).data,
        })
        _set_refresh_cookie(response, token)
        return response


@extend_schema(tags=["auth"])
class RefreshView(CookieAuthView):
    @extend_schema(request=None, responses=TokenSerializer)
    def post(self, request):
        _, token = auth_service.rotate(
            request.COOKIES.get(settings.REFRESH_COOKIE_NAME))
        response = Response({"access": str(token.access_token)})
        _set_refresh_cookie(response, token)
        return response


@extend_schema(tags=["auth"])
class LogoutView(CookieAuthView):
    @extend_schema(request=None, responses={204: None})
    def post(self, request):
        auth_service.sign_out(
            request.COOKIES.get(settings.REFRESH_COOKIE_NAME))
        response = Response(status=status.HTTP_204_NO_CONTENT)
        _clear_refresh_cookie(response)
        return response


@extend_schema(tags=["auth"])
class MeView(APIView):
    @extend_schema(responses=UserSerializer)
    def get(self, request):
        return Response(UserSerializer(request.user).data)
