from django.db.models import Count, Q

from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from brand_api.models import Role
from contact_api.models import Contact, ContactList, ContactListMember
from contact_api.serializers import (
    ContactIdsSerializer,
    ContactListSerializer,
)
from KReachBackend.core.brand_scope import BrandScopedViewSet


@extend_schema(tags=["contact lists"])
class ContactListViewSet(
        mixins.ListModelMixin, mixins.RetrieveModelMixin,
        mixins.CreateModelMixin, mixins.UpdateModelMixin,
        mixins.DestroyModelMixin, BrandScopedViewSet):
    queryset = ContactList.objects.filter(deleted_at__isnull=True)
    serializer_class = ContactListSerializer
    http_method_names = [
        "get", "post", "patch", "delete", "head", "options"]
    required_roles = {
        "list": Role.VIEWER,
        "retrieve": Role.VIEWER,
        "create": Role.EDITOR,
        "partial_update": Role.EDITOR,
        "destroy": Role.EDITOR,
        "add_contacts": Role.EDITOR,
        "remove_contacts": Role.EDITOR,
    }

    def get_queryset(self):
        return super().get_queryset().annotate(contact_count=Count(
            "members", filter=Q(members__contact__deleted_at__isnull=True)))

    def perform_create(self, serializer):
        serializer.save(
            brand=self.brand, created_by=self.request.user,
            updated_by=self.request.user)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)

    def perform_destroy(self, instance):
        if instance.campaigns.filter(
                status__in=("draft", "scheduled", "sending")).exists():
            raise ValidationError({"non_field_errors": [
                "An unfinished campaign uses this list."]})
        instance.soft_delete()

    def _contacts(self, request):
        """Every id must be a contact of this brand."""
        serializer = ContactIdsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        ids = set(serializer.validated_data["contact_ids"])
        contacts = list(Contact.objects.filter(
            brand=self.brand, pk__in=ids, deleted_at__isnull=True))
        if len(contacts) != len(ids):
            raise ValidationError(
                {"contact_ids": ["Some of these contacts do not exist."]})
        return contacts

    @extend_schema(request=ContactIdsSerializer, responses={204: None})
    @action(detail=True, methods=["post"], url_path="add-contacts")
    def add_contacts(self, request, **kwargs):
        contact_list = self.get_object()
        ContactListMember.objects.bulk_create([
            ContactListMember(contact_list=contact_list, contact=contact)
            for contact in self._contacts(request)
        ], ignore_conflicts=True)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(request=ContactIdsSerializer, responses={204: None})
    @action(detail=True, methods=["post"], url_path="remove-contacts")
    def remove_contacts(self, request, **kwargs):
        ContactListMember.objects.filter(
            contact_list=self.get_object(),
            contact__in=self._contacts(request)).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
