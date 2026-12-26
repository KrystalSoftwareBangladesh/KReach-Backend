from rest_framework import serializers

from brand_api.models import Channel
from contact_api.models import Contact
from contact_api.services.status import STATUSES


class ContactSerializer(serializers.ModelSerializer):
    sms_status = serializers.ChoiceField(choices=STATUSES, read_only=True)
    email_status = serializers.ChoiceField(choices=STATUSES, read_only=True)
    lists = serializers.PrimaryKeyRelatedField(many=True, read_only=True)

    class Meta:
        model = Contact
        fields = (
            "id", "name", "phone", "email", "sms_status", "email_status",
            "lists", "created_at")
        read_only_fields = fields


class ConsentInputSerializer(serializers.Serializer):
    channels = serializers.MultipleChoiceField(choices=Channel.choices)
    source = serializers.CharField(max_length=200)


class ContactWriteSerializer(serializers.Serializer):
    name = serializers.CharField(
        max_length=200, required=False, allow_blank=True)
    phone = serializers.CharField(
        max_length=30, required=False, allow_blank=True)
    email = serializers.CharField(
        max_length=254, required=False, allow_blank=True)
    consent = ConsentInputSerializer(required=False)
