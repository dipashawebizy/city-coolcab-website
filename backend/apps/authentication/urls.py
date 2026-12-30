from django.urls import path

from apps.authentication.views import (
    PartnerProfileView,
    SendOtpView,
    UserProfileView,
    VerifyOtpView,
)

urlpatterns = [
    path("auth/login/otp/", SendOtpView.as_view(), name="auth-login-otp"),
    path("auth/login/otp-verify/", VerifyOtpView.as_view(), name="auth-login-otp-verify"),
    path("partner/profile/", PartnerProfileView.as_view(), name="partner-profile"),
    path("user/profile/", UserProfileView.as_view(), name="user-profile"),
]
