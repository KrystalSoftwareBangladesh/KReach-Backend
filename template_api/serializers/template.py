from rest_framework import serializers

from brand_api.models import Channel
from template_api.models import Template
from template_api.services.content import clean_content


class TemplateSerializer(serializers.ModelSerializer):
    subject = serializers.CharField(
        max_length=200, required=False, allow_blank=True)
    body = serializers.CharField(trim_whitespace=False)

    class Meta:
        model = Template
        fields = ("id", "channel", "name", "subject", "body", "updated_at")
        read_only_fields = ("id", "updated_at")

    def validate(self, attrs):
        current = self.instance
        channel = attrs.get("channel", current and current.channel)
        if current and channel != current.channel:
            raise serializers.ValidationError(
                {"channel": ["The channel cannot be changed."]})
        attrs["subject"], attrs["body"] = clean_content(
            channel,
            attrs.get("subject", current.subject if current else ""),
            attrs.get("body", current.body if current else ""))
        name = attrs.get("name", current and current.name)
        taken = Template.objects.filter(
            brand=self.context["view"].brand, channel=channel,
            name__iexact=name, deleted_at__isnull=True)
        if current:
            taken = taken.exclude(pk=current.pk)
        if taken.exists():
            raise serializers.ValidationError(
                {"name": ["This brand already has a template with this "
                          "name."]})
        return attrs


class PreviewSerializer(serializers.Serializer):
    channel = serializers.ChoiceField(choices=Channel.choices)
    subject = serializers.CharField(
        max_length=200, required=False, allow_blank=True, default="")
    body = serializers.CharField(trim_whitespace=False)
    sample_name = serializers.CharField(
        max_length=200, required=False, allow_blank=True, default="")


class PreviewResultSerializer(serializers.Serializer):
    subject = serializers.CharField()
    body = serializers.CharField()
    characters = serializers.IntegerField()
    encoding = serializers.CharField(allow_blank=True)
    parts = serializers.IntegerField()
