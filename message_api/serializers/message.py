from rest_framework import serializers

from message_api.models import Message
from message_api.services.rendering import outgoing


class MessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = Message
        fields = (
            "id", "channel", "address", "name", "status", "is_test",
            "skip_reason", "error", "created_at", "sent_at")
        read_only_fields = fields


class MessageDetailSerializer(MessageSerializer):
    """With the text as the recipient got it."""

    subject = serializers.SerializerMethodField()
    body = serializers.SerializerMethodField()
    sender_name = serializers.CharField(source="sender.name", read_only=True)

    class Meta(MessageSerializer.Meta):
        fields = MessageSerializer.Meta.fields + (
            "subject", "body", "sender_name", "attempts",
            "provider_message_id")
        read_only_fields = fields

    def get_subject(self, message) -> str:
        return outgoing(message).subject

    def get_body(self, message) -> str:
        return outgoing(message).body


class TestSendSerializer(serializers.Serializer):
    sender_id = serializers.IntegerField()
    to = serializers.CharField(max_length=254)
    subject = serializers.CharField(
        max_length=200, required=False, allow_blank=True, default="")
    body = serializers.CharField(trim_whitespace=False)
    masked = serializers.BooleanField(default=True)


class DeliverySerializer(serializers.Serializer):
    report = serializers.JSONField()
