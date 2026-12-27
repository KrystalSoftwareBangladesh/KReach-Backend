from rest_framework import serializers


class MessageCountsSerializer(serializers.Serializer):
    waiting = serializers.IntegerField()
    queued = serializers.IntegerField()
    sending = serializers.IntegerField()
    sent = serializers.IntegerField()
    failed = serializers.IntegerField()
    skipped = serializers.IntegerField()
    cancelled = serializers.IntegerField()


class CampaignCountsSerializer(serializers.Serializer):
    draft = serializers.IntegerField()
    scheduled = serializers.IntegerField()
    sending = serializers.IntegerField()
    completed = serializers.IntegerField()
    cancelled = serializers.IntegerField()


class ChannelSummarySerializer(serializers.Serializer):
    messages = MessageCountsSerializer()
    failure_rate = serializers.FloatField(allow_null=True)
    campaigns = CampaignCountsSerializer()
    stalled = serializers.IntegerField()
    unsubscribed = serializers.IntegerField()
    do_not_message = serializers.IntegerField()


class SummarySerializer(serializers.Serializer):
    period = serializers.CharField()
    contacts = serializers.IntegerField()
    lists = serializers.IntegerField()
    sms = ChannelSummarySerializer()
    email = ChannelSummarySerializer()
