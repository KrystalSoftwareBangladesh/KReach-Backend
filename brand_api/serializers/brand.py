from zoneinfo import available_timezones

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from brand_api.models import Brand, Role
from brand_api.serializers.fields import ROLE_NAMES


class BrandSerializer(serializers.ModelSerializer):
    role = serializers.SerializerMethodField()

    class Meta:
        model = Brand
        fields = (
            "id", "name", "slug", "timezone", "country", "accent_color",
            "is_active", "role")
        read_only_fields = ("id", "slug", "is_active")

    def to_internal_value(self, data):
        country = data.get("country") if hasattr(data, "get") else None
        if isinstance(country, str):
            data = data.copy()
            data["country"] = country.strip().upper()
        return super().to_internal_value(data)

    def validate_timezone(self, value):
        if value not in available_timezones():
            raise serializers.ValidationError(
                "Enter a time zone such as Asia/Dhaka.")
        return value

    @extend_schema_field(serializers.ChoiceField(
        choices=list(ROLE_NAMES.values())))
    def get_role(self, brand):
        """The caller's role; a superuser acts as admin everywhere."""
        user = self.context["request"].user
        if user.is_superuser:
            return ROLE_NAMES[Role.ADMIN]
        return ROLE_NAMES[brand.own_role]  # annotated by the view
