from rest_framework import serializers

from account_api.models import User
from brand_api.models import BrandMembership
from brand_api.serializers.fields import RoleField


class MemberUserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ("id", "email", "name", "is_active")
        read_only_fields = fields


class MemberSerializer(serializers.ModelSerializer):
    user = MemberUserSerializer(read_only=True)
    role = RoleField(read_only=True)

    class Meta:
        model = BrandMembership
        fields = ("id", "user", "role", "created_at")
        read_only_fields = fields


class MemberCreateSerializer(serializers.Serializer):
    email = serializers.EmailField()
    role = RoleField()


class MemberRoleSerializer(serializers.Serializer):
    role = RoleField()
