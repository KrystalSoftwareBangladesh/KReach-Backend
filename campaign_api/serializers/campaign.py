from django.db.models import Count

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from brand_api.models import SenderAccount
from campaign_api.models import Campaign
from campaign_api.services.lifecycle import is_stalled
from contact_api.models import Contact, ContactList
from template_api.services.content import clean_content


class CountsSerializer(serializers.Serializer):
    total = serializers.IntegerField()
    waiting = serializers.IntegerField()
    queued = serializers.IntegerField()
    sending = serializers.IntegerField()
    sent = serializers.IntegerField()
    failed = serializers.IntegerField()
    skipped = serializers.IntegerField()
    cancelled = serializers.IntegerField()


class CampaignSerializer(serializers.ModelSerializer):
    sender_id = serializers.IntegerField()
    list_ids = serializers.ListField(
        child=serializers.IntegerField(), required=False, max_length=200)
    contact_ids = serializers.ListField(
        child=serializers.IntegerField(), required=False, max_length=5000)
    subject = serializers.CharField(
        max_length=200, required=False, allow_blank=True)
    body = serializers.CharField(trim_whitespace=False)
    batch_size = serializers.IntegerField(
        required=False, min_value=1, max_value=1000)
    batch_gap_seconds = serializers.IntegerField(
        required=False, min_value=10, max_value=3600)
    counts = serializers.SerializerMethodField()
    stalled = serializers.SerializerMethodField()

    class Meta:
        model = Campaign
        fields = (
            "id", "channel", "name", "sender_id", "subject", "body", "masked",
            "audience", "list_ids", "contact_ids", "batch_size",
            "batch_gap_seconds", "status", "scheduled_at", "started_at",
            "completed_at", "cancelled_at", "created_at", "counts",
            "stalled")
        read_only_fields = (
            "id", "status", "scheduled_at", "started_at", "completed_at",
            "cancelled_at", "created_at")

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["list_ids"] = [item.pk for item in instance.lists.all()]
        data["contact_ids"] = [item.pk for item in instance.contacts.all()]
        return data

    @extend_schema_field(CountsSerializer)
    def get_counts(self, campaign):
        rows = campaign.messages.values("status").annotate(n=Count("pk"))
        counts = dict.fromkeys(
            ("waiting", "queued", "sending", "sent", "failed", "skipped",
             "cancelled"), 0)
        counts.update({row["status"]: row["n"] for row in rows})
        return {"total": sum(counts.values()), **counts}

    def get_stalled(self, campaign) -> bool:
        return is_stalled(campaign)

    def validate(self, attrs):
        brand = self.context["view"].brand
        current = self.instance

        def value(name, default=""):
            if name in attrs:
                return attrs[name]
            return getattr(current, name) if current else default

        channel = value("channel")
        if current and channel != current.channel:
            raise serializers.ValidationError(
                {"channel": ["The channel cannot be changed."]})
        if not SenderAccount.objects.filter(
                brand=brand, channel=channel, pk=value("sender_id", None),
                deleted_at__isnull=True).exists():
            raise serializers.ValidationError(
                {"sender_id": ["Choose a sender of this channel."]})
        attrs["subject"], attrs["body"] = clean_content(
            channel, value("subject"), value("body"))
        self._validate_audience(attrs, brand, value("audience", "all"))
        return attrs

    def _validate_audience(self, attrs, brand, audience):
        choices = {
            Campaign.Audience.LISTS: ("list_ids", "lists", ContactList),
            Campaign.Audience.CONTACTS: ("contact_ids", "contacts", Contact),
        }
        for kind, (name, relation, model) in choices.items():
            if kind != audience:
                attrs[name] = []
                continue
            if name not in attrs:
                current = self.instance
                attrs[name] = list(getattr(current, relation).values_list(
                    "pk", flat=True)) if current else []
            ids = set(attrs[name])
            found = model.objects.filter(
                brand=brand, pk__in=ids, deleted_at__isnull=True).count()
            if not ids or found != len(ids):
                raise serializers.ValidationError(
                    {name: ["Choose at least one from this brand."]})

    def create(self, validated_data):
        lists = validated_data.pop("list_ids", [])
        contacts = validated_data.pop("contact_ids", [])
        campaign = super().create(validated_data)
        campaign.lists.set(lists)
        campaign.contacts.set(contacts)
        return campaign

    def update(self, instance, validated_data):
        lists = validated_data.pop("list_ids", None)
        contacts = validated_data.pop("contact_ids", None)
        campaign = super().update(instance, validated_data)
        if lists is not None:
            campaign.lists.set(lists)
        if contacts is not None:
            campaign.contacts.set(contacts)
        return campaign


class SendSerializer(serializers.Serializer):
    """Without a time the campaign is sent now."""

    scheduled_at = serializers.DateTimeField(required=False, allow_null=True)

    def __init__(self, *args, zone=None, **kwargs):
        super().__init__(*args, **kwargs)
        if zone:
            # A time without an offset is in the brand's timezone.
            self.fields["scheduled_at"].timezone = zone


class SentSerializer(serializers.Serializer):
    campaign = CampaignSerializer()
    warning = serializers.CharField(allow_blank=True)


class AudienceSerializer(serializers.Serializer):
    total = serializers.IntegerField()
    sendable = serializers.IntegerField()
    no_address = serializers.IntegerField()
    no_consent = serializers.IntegerField()
    suppressed = serializers.IntegerField()
