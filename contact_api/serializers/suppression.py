from rest_framework import serializers

from contact_api.models import Suppression
from contact_api.serializers.importing import RowErrorSerializer


class SuppressionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Suppression
        fields = (
            "id", "channel", "address", "reason", "note", "created_at",
            "removed_at", "removal_reason")
        read_only_fields = fields


class SuppressionAddSerializer(serializers.Serializer):
    """`addresses` (one per line or comma separated) or a `file`."""

    addresses = serializers.CharField(required=False)
    file = serializers.FileField(required=False)
    add_leading_zero = serializers.BooleanField(default=False)
    note = serializers.CharField(
        max_length=200, required=False, allow_blank=True, default="")

    def validate(self, attrs):
        if bool(attrs.get("file")) == bool(attrs.get("addresses")):
            raise serializers.ValidationError(
                {"addresses": ["Enter addresses or send a file."]})
        return attrs


class SuppressionAddResultSerializer(serializers.Serializer):
    added = serializers.IntegerField()
    existing = serializers.IntegerField()
    invalid_count = serializers.IntegerField()
    invalid = RowErrorSerializer(many=True)


class SuppressionRemoveSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=200)
