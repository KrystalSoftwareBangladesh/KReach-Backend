from rest_framework import serializers

from account_api.models import User


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ("id", "email", "name", "is_superuser")
        read_only_fields = fields


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(
        trim_whitespace=False, max_length=128, write_only=True)


class TokenSerializer(serializers.Serializer):
    access = serializers.CharField()


class SessionSerializer(TokenSerializer):
    user = UserSerializer()
