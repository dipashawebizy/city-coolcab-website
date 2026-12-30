from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase
from rest_framework.test import APIClient


def _mock_response(status_code=200, json_body=None):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = json_body if json_body is not None else {}
    resp.text = ""
    return resp


class AuthenticationApiTests(SimpleTestCase):
    def setUp(self):
        self.client = APIClient()

    @patch("services.pronto_client.requests.request")
    def test_send_otp_normalizes_mobile_and_injects_partner_code(self, mock_req):
        mock_req.return_value = _mock_response(200, {"success": True, "status": 200, "data": {"sent": True}})

        resp = self.client.post("/v1/user/auth/login/otp/", {"mobile": "9876543210"}, format="json")

        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.data["success"])
        args, kwargs = mock_req.call_args
        self.assertEqual(kwargs["method"], "POST")
        self.assertEqual(kwargs["url"], "https://prontocabs.in/app/__consumer/auth/login-otp")
        self.assertEqual(kwargs["headers"]["X-Partner-Code"], "annapurna")
        self.assertEqual(
            kwargs["json"],
            {"mobile": "+919876543210", "partnerCode": "annapurna", "whatsapp_otp": True},
        )

    def test_verify_otp_requires_name(self):
        resp = self.client.post(
            "/v1/user/auth/login/otp-verify/",
            {"mobile": "9876543210", "otp": "1234"},
            format="json",
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn("name", resp.data["details"])

    @patch("services.pronto_client.requests.request")
    def test_verify_otp_normalizes_token_keys(self, mock_req):
        mock_req.return_value = _mock_response(
            200,
            {
                "success": True,
                "status": 200,
                "data": {"access_token": "jwt-access", "refreshToken": "jwt-refresh", "user": {"id": 1}},
            },
        )

        resp = self.client.post(
            "/v1/user/auth/login/otp-verify/",
            {"mobile": "9876543210", "otp": "1234", "name": "Ravi"},
            format="json",
        )

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["data"]["access"], "jwt-access")
        self.assertEqual(resp.data["data"]["refresh"], "jwt-refresh")

    @patch("services.pronto_client.requests.request")
    def test_partner_profile_allows_unauthenticated(self, mock_req):
        mock_req.return_value = _mock_response(200, {"success": True, "status": 200, "data": {"name": "Annapurna"}})

        resp = self.client.get("/v1/user/partner/profile/")

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(mock_req.call_args.kwargs["url"], "https://prontocabs.in/app/__consumer/partner/profile")
        self.assertNotIn("Authorization", mock_req.call_args.kwargs["headers"])

    def test_user_profile_requires_bearer_token(self):
        resp = self.client.get("/v1/user/user/profile/")
        self.assertEqual(resp.status_code, 401)
        self.assertFalse(resp.data["success"])

    @patch("services.pronto_client.requests.request")
    def test_user_profile_forwards_bearer_token(self, mock_req):
        mock_req.return_value = _mock_response(200, {"success": True, "status": 200, "data": {"name": "Ravi"}})

        resp = self.client.get("/v1/user/user/profile/", HTTP_AUTHORIZATION="Bearer test-jwt")

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(mock_req.call_args.kwargs["headers"]["Authorization"], "Bearer test-jwt")

    def test_cors_preflight_allows_custom_headers(self):
        resp = self.client.options(
            "/v1/user/auth/login/otp/",
            HTTP_ORIGIN="http://localhost:5500",
            HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST",
        )
        self.assertEqual(resp.status_code, 204)
        self.assertEqual(resp["Access-Control-Allow-Origin"], "http://localhost:5500")
        self.assertIn("X-Partner-Code", resp["Access-Control-Allow-Headers"])
