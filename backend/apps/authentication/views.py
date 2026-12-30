from rest_framework import status
from rest_framework.views import APIView

from apps.authentication.serializers import (
    LoginOtpRequestSerializer,
    LoginOtpVerifySerializer,
)
from services.pronto_client import (
    error_response,
    extract_bearer_token,
    get_partner_code,
    normalize_auth_tokens,
    proxy_to_response,
    require_bearer_token,
)


class SendOtpView(APIView):
    """POST /v1/user/auth/login/otp/ -> provider POST /auth/login-otp."""

    def post(self, request):
        serializer = LoginOtpRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return error_response(
                "Invalid OTP request.",
                status.HTTP_400_BAD_REQUEST,
                details=serializer.errors,
            )

        data = serializer.validated_data
        partner_code = get_partner_code(request, data.get("partnerCode"))
        payload = {
            "mobile": data["mobile"],
            "partnerCode": partner_code,
            "whatsapp_otp": data["whatsapp_otp"],
        }
        return proxy_to_response(
            "POST",
            "/auth/login-otp",
            partner_code=partner_code,
            json_body=payload,
        )


class VerifyOtpView(APIView):
    """POST /v1/user/auth/login/otp-verify/ -> provider POST /auth/login-otp-verify."""

    def post(self, request):
        serializer = LoginOtpVerifySerializer(data=request.data)
        if not serializer.is_valid():
            return error_response(
                "Invalid OTP verification request.",
                status.HTTP_400_BAD_REQUEST,
                details=serializer.errors,
            )

        data = serializer.validated_data
        partner_code = get_partner_code(request, data.get("partnerCode"))
        payload = {
            "mobile": data["mobile"],
            "otp": data["otp"],
            "partnerCode": partner_code,
            "whatsapp_otp": data["whatsapp_otp"],
            "name": data["name"],
        }
        return proxy_to_response(
            "POST",
            "/auth/login-otp-verify",
            partner_code=partner_code,
            json_body=payload,
            transform=normalize_auth_tokens,
        )


class PartnerProfileView(APIView):
    """GET /v1/user/partner/profile/ -> provider GET /partner/profile (optional JWT)."""

    def get(self, request):
        partner_code = get_partner_code(request)
        token = extract_bearer_token(request)
        return proxy_to_response(
            "GET",
            "/partner/profile",
            partner_code=partner_code,
            token=token,
        )


class UserProfileView(APIView):
    """GET /v1/user/user/profile/ -> provider GET /user/profile (JWT required)."""

    def get(self, request):
        token, auth_error = require_bearer_token(request)
        if auth_error:
            return auth_error
        partner_code = get_partner_code(request)
        return proxy_to_response(
            "GET",
            "/user/profile",
            partner_code=partner_code,
            token=token,
        )
