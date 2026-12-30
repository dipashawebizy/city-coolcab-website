from rest_framework import serializers

from services.pronto_client import normalize_indian_mobile


class LoginOtpRequestSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=150, required=False, allow_blank=False)
    mobile = serializers.CharField(max_length=20)
    partnerCode = serializers.CharField(max_length=64, required=False, allow_blank=False)
    whatsapp_otp = serializers.BooleanField(required=False, default=True)

    def validate_name(self, value: str) -> str:
        return value.strip()

    def validate_mobile(self, value: str) -> str:
        normalized = normalize_indian_mobile(value)
        if not normalized.startswith("+") or not normalized[1:].isdigit() or not (8 <= len(normalized) - 1 <= 15):
            raise serializers.ValidationError("Enter a valid 10-digit Indian mobile number or E.164 number.")
        return normalized


class LoginOtpVerifySerializer(serializers.Serializer):
    name = serializers.CharField(max_length=150, required=True, allow_blank=False)
    mobile = serializers.CharField(max_length=20)
    otp = serializers.CharField(min_length=4, max_length=8)
    partnerCode = serializers.CharField(max_length=64, required=False, allow_blank=False)
    whatsapp_otp = serializers.BooleanField(required=False, default=True)

    def validate_name(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Name is required.")
        return cleaned

    def validate_mobile(self, value: str) -> str:
        normalized = normalize_indian_mobile(value)
        if not normalized.startswith("+") or not normalized[1:].isdigit() or not (8 <= len(normalized) - 1 <= 15):
            raise serializers.ValidationError("Enter a valid 10-digit Indian mobile number or E.164 number.")
        return normalized

    def validate_otp(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned.isdigit():
            raise serializers.ValidationError("OTP must contain digits only.")
        return cleaned
