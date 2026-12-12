from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from .phones import normalize_phone
from .models import User
from .roles import ROLE_PERMISSIONS

class PhoneField(serializers.CharField):
    def to_internal_value(self, data):
        if not isinstance(data, str):
            raise serializers.ValidationError("Phone number must be a string.")
        value = super().to_internal_value(data)
        try:
            return normalize_phone(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages)

class OTPRequestSerializer(serializers.Serializer):
    phone_number = PhoneField(max_length=40)

class CodeField(serializers.RegexField):
    def to_internal_value(self, data):
        if not isinstance(data, str):
            raise serializers.ValidationError("Code must be a six-character string.")
        return super().to_internal_value(data)

class OTPVerifySerializer(OTPRequestSerializer):
    challenge_id = serializers.UUIDField()
    code = CodeField(regex=r"\A[0-9]{6}\Z", min_length=6, max_length=6, trim_whitespace=False)

class ProfileSerializer(serializers.ModelSerializer):
    roles = serializers.SerializerMethodField()
    permissions = serializers.SerializerMethodField()
    default_address = serializers.CharField(max_length=1000, required=False, allow_blank=True)

    class Meta:
        model = User
        fields = ["id", "phone_number", "first_name", "last_name", "email", "default_address", "phone_verified_at", "roles", "permissions"]
        read_only_fields = ["id", "phone_number", "phone_verified_at", "roles", "permissions"]

    def get_roles(self, obj):
        roles = list(obj.groups.filter(name__in=ROLE_PERMISSIONS).order_by("name").values_list("name",flat=True))
        return roles + (["Administrator"] if obj.is_superuser else [])

    def get_permissions(self, obj):
        return sorted(obj.get_all_permissions())
