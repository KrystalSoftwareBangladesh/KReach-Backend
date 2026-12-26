from django.db.models import Prefetch, Q

from drf_spectacular.utils import extend_schema, OpenApiParameter
from rest_framework import mixins, status
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from brand_api.models import Role
from contact_api.models import Contact, ContactList
from contact_api.serializers import (
    ContactSerializer,
    ContactWriteSerializer,
    ImportResultSerializer,
    ImportSerializer,
)
from contact_api.services import contacts as service
from contact_api.services.importing import import_contacts
from contact_api.services.status import with_status
from contact_api.services.tables import read_rows
from KReachBackend.core.brand_scope import BrandScopedViewSet


@extend_schema(tags=["contacts"])
class ContactViewSet(
        mixins.ListModelMixin, mixins.RetrieveModelMixin,
        BrandScopedViewSet):
    queryset = Contact.objects.filter(deleted_at__isnull=True)
    serializer_class = ContactSerializer
    required_roles = {
        "list": Role.VIEWER,
        "retrieve": Role.VIEWER,
        "create": Role.EDITOR,
        "partial_update": Role.EDITOR,
        "destroy": Role.EDITOR,
        "import_contacts": Role.EDITOR,
    }

    def get_queryset(self):
        return with_status(super().get_queryset()).prefetch_related(
            Prefetch("lists", ContactList.objects.filter(
                deleted_at__isnull=True)))

    def filter_queryset(self, queryset):
        search = self.request.query_params.get("search", "").strip()
        if search:
            queryset = queryset.filter(
                Q(name__icontains=search) | Q(phone__icontains=search)
                | Q(email__icontains=search))
        list_id = self.request.query_params.get("list")
        if list_id:
            if not list_id.isdigit():
                raise ValidationError({"list": ["Enter a list id."]})
            queryset = queryset.filter(memberships__contact_list=list_id)
        return queryset

    @extend_schema(parameters=[
        OpenApiParameter("search", str), OpenApiParameter("list", int)])
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    def _saved(self, contact):
        return ContactSerializer(self.get_queryset().get(pk=contact.pk)).data

    def _save(self, request, contact=None):
        serializer = ContactWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return service.save_contact(
            brand=self.brand, data=serializer.validated_data,
            by=request.user, contact=contact)

    @extend_schema(
        request=ContactWriteSerializer, responses={201: ContactSerializer})
    def create(self, request, **kwargs):
        contact = self._save(request)
        return Response(
            self._saved(contact), status=status.HTTP_201_CREATED)

    @extend_schema(
        request=ContactWriteSerializer, responses=ContactSerializer)
    def partial_update(self, request, **kwargs):
        return Response(self._saved(self._save(request, self.get_object())))

    @extend_schema(responses={204: None})
    def destroy(self, request, **kwargs):
        service.delete_contact(brand=self.brand, contact=self.get_object())
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(
        request={"multipart/form-data": ImportSerializer},
        responses=ImportResultSerializer)
    @action(detail=False, methods=["post"], url_path="import")
    def import_contacts(self, request, **kwargs):
        serializer = ImportSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        contact_list = None
        if "list_id" in data:
            contact_list = ContactList.objects.filter(
                brand=self.brand, pk=data["list_id"],
                deleted_at__isnull=True).first()
            if contact_list is None:
                raise ValidationError({"list_id": ["No such list."]})
        result = import_contacts(
            brand=self.brand, by=request.user, contact_list=contact_list,
            rows=read_rows(
                file=data.get("file"), text=data.get("text", "")),
            consent={
                "channels": sorted(data["channels"]),
                "source": data["source"]},
            add_leading_zero=data["add_leading_zero"],
            commit=data["commit"])
        return Response(result)
