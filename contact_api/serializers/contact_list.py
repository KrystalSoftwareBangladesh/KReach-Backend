from rest_framework import serializers

from contact_api.models import ContactList


class ContactListSerializer(serializers.ModelSerializer):
    contact_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = ContactList
        fields = ("id", "name", "contact_count")

    def validate_name(self, value):
        taken = ContactList.objects.filter(
            brand=self.context["view"].brand, name__iexact=value,
            deleted_at__isnull=True)
        if self.instance:
            taken = taken.exclude(pk=self.instance.pk)
        if taken.exists():
            raise serializers.ValidationError(
                "This brand already has a list with this name.")
        return value


class ContactIdsSerializer(serializers.Serializer):
    contact_ids = serializers.ListField(
        child=serializers.IntegerField(), allow_empty=False, max_length=1000)
