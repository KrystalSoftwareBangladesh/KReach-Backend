from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from message_api.services import unsubscribe


class UnsubscribeSerializer(serializers.Serializer):
    brand = serializers.CharField()
    address = serializers.CharField()
    unsubscribed = serializers.BooleanField()


@extend_schema(tags=["unsubscribe"])
class UnsubscribeView(APIView):
    """
    Public. Reading changes nothing, because mail scanners open links; only a
    POST unsubscribes, from the page or a mail program's one-click button.
    """

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "unsubscribe"

    def _message(self, token):
        message = unsubscribe.find(token)
        if message is None:
            raise NotFound()
        return message

    def _answer(self, message):
        return Response({
            "brand": message.brand.name,
            "address": unsubscribe.masked_address(message.address),
            "unsubscribed": unsubscribe.is_unsubscribed(message)})

    @extend_schema(responses=UnsubscribeSerializer)
    def get(self, request, token):
        return self._answer(self._message(token))

    @extend_schema(request=None, responses=UnsubscribeSerializer)
    def post(self, request, token):
        message = self._message(token)
        unsubscribe.unsubscribe(message)
        return self._answer(message)
