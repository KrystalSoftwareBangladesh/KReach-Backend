from rest_framework import serializers

from brand_api.models import Channel, SenderAccount


class SenderAccountSummarySerializer(serializers.ModelSerializer):
    """What any member of the brand may see."""

    class Meta:
        model = SenderAccount
        fields = ("id", "name", "channel", "provider")
        read_only_fields = fields


class SenderAccountSerializer(serializers.ModelSerializer):
    """For brand admins. Secrets are reported by name only."""

    saved_credentials = serializers.SerializerMethodField()

    class Meta:
        model = SenderAccount
        fields = (
            "id", "name", "channel", "provider", "config",
            "saved_credentials", "rate_limit_per_minute")
        read_only_fields = fields

    def get_saved_credentials(self, account) -> list[str]:
        return sorted(account.get_credentials())


class SenderAccountUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=100)
    config = serializers.DictField()
    credentials = serializers.DictField(write_only=True, required=False)
    rate_limit_per_minute = serializers.IntegerField(
        min_value=1, max_value=100000, required=False)


class SenderAccountCreateSerializer(SenderAccountUpdateSerializer):
    channel = serializers.ChoiceField(choices=Channel.choices)
    provider = serializers.CharField(max_length=30)
    config = serializers.DictField(required=False)


class ProviderFieldSerializer(serializers.Serializer):
    name = serializers.CharField()
    label = serializers.CharField()
    type = serializers.CharField()
    required = serializers.BooleanField()
    choices = serializers.ListField(child=serializers.CharField())
    binds_secrets = serializers.BooleanField()


class ProviderSerializer(serializers.Serializer):
    key = serializers.CharField()
    channel = serializers.CharField()
    label = serializers.CharField()
    config = ProviderFieldSerializer(many=True)
    secrets = ProviderFieldSerializer(many=True)
