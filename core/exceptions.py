"""One error shape for every response:
{"success": false, "message": "...", "errors": {"field": ["..."]}}
"""
import logging

from django.http import JsonResponse

from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

logger = logging.getLogger(__name__)

SERVER_ERROR = "Something went wrong. Please try again."


def _body(message, errors=None):
    return {"success": False, "message": message, "errors": errors or {}}


def exception_handler(exc, context):
    response = drf_exception_handler(exc, context)
    if response is None:
        logger.error("Unhandled API error", exc_info=exc)
        return Response(
            _body(SERVER_ERROR),
            status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    data = response.data
    if isinstance(exc, ValidationError):
        if not isinstance(data, dict):
            data = {"non_field_errors": data}
        response.data = _body("Please correct the errors below.", data)
    else:
        response.data = _body(str(data.get("detail", SERVER_ERROR)))
    return response


def not_found(request, exception=None):
    return JsonResponse(_body("Not found."), status=404)


def server_error(request):
    return JsonResponse(_body(SERVER_ERROR), status=500)
