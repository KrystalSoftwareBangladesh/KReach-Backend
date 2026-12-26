from rest_framework import serializers

from brand_api.models import Channel


class ImportSerializer(serializers.Serializer):
    """
    Send `file` or `text`. Nothing is saved unless `commit` is true, which is
    the safe default for form uploads that leave it out.
    """

    file = serializers.FileField(required=False)
    text = serializers.CharField(required=False, trim_whitespace=False)
    channels = serializers.MultipleChoiceField(
        choices=Channel.choices, allow_empty=False)
    source = serializers.CharField(max_length=200)
    confirmed = serializers.BooleanField()
    list_id = serializers.IntegerField(required=False)
    add_leading_zero = serializers.BooleanField(default=False)
    commit = serializers.BooleanField(default=False)

    def validate_confirmed(self, value):
        if not value:
            raise serializers.ValidationError(
                "Confirm that these people agreed to be messaged.")
        return value

    def validate(self, attrs):
        if bool(attrs.get("file")) == bool(attrs.get("text", "").strip()):
            raise serializers.ValidationError(
                {"file": ["Send a file or pasted text."]})
        return attrs


class RowErrorSerializer(serializers.Serializer):
    line = serializers.IntegerField()
    message = serializers.CharField()


class ImportResultSerializer(serializers.Serializer):
    committed = serializers.BooleanField()
    created = serializers.IntegerField()
    updated = serializers.IntegerField()
    unchanged = serializers.IntegerField()
    suppressed = serializers.IntegerField()
    leading_zero_added = serializers.IntegerField()
    error_count = serializers.IntegerField()
    errors = RowErrorSerializer(many=True)
