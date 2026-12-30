import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase, override_settings
from openpyxl import load_workbook
from rest_framework.test import APIClient


def _mock_response(status_code=200, json_body=None):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = json_body if json_body is not None else {}
    resp.text = ""
    return resp


class BookingsApiTests(SimpleTestCase):
    def setUp(self):
        self.client = APIClient()
        self.auth = {"HTTP_AUTHORIZATION": "Bearer test-jwt"}
        self._tmpdir = tempfile.TemporaryDirectory()
        self.excel_path = Path(self._tmpdir.name) / "submissions.xlsx"

    def tearDown(self):
        self._tmpdir.cleanup()

    def _read_excel_rows(self):
        wb = load_workbook(self.excel_path)
        ws = wb.active
        return list(ws.iter_rows(values_only=True))

    @patch("services.pronto_client.requests.request")
    def test_packages_adds_unique_sorted_categories(self, mock_req):
        mock_req.return_value = _mock_response(
            200,
            {
                "success": True,
                "status": 200,
                "data": {
                    "packages": [
                        {"id": 1, "package_name": "Local 8h", "category": "Sedan", "is_corporate": False},
                        {"id": 2, "package_name": "Airport", "category": "Hatchback", "is_corporate": False},
                        {"id": 3, "package_name": "Corp", "category": "Luxury", "is_corporate": True},
                        {"id": 4, "package_name": "Local 4h", "car_model": {"category": "sedan"}, "is_corporate": False},
                    ]
                },
            },
        )

        resp = self.client.get("/v1/user/enquiry/packages/", **self.auth)

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["data"]["categories"], ["Hatchback", "Sedan"])
        self.assertEqual(len(resp.data["data"]["packages"]), 4)

    def test_terms_requires_trip_type(self):
        resp = self.client.get("/v1/user/enquiry/terms/", **self.auth)
        self.assertEqual(resp.status_code, 400)

    @patch("services.pronto_client.requests.request")
    def test_terms_forwards_query_params(self, mock_req):
        mock_req.return_value = _mock_response(200, {"success": True, "status": 200, "data": {"terms": "Toll extra"}})

        resp = self.client.get("/v1/user/enquiry/terms/?trip_type=local&car_category=sedan", **self.auth)

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(mock_req.call_args.kwargs["params"], {"trip_type": "local", "car_category": "sedan"})

    def test_booking_and_enquiry_require_login(self):
        booking_resp = self.client.post("/v1/user/booking/", {}, format="json")
        enquiry_resp = self.client.post("/v1/user/enquiry/", {}, format="json")
        self.assertEqual(booking_resp.status_code, 401)
        self.assertEqual(enquiry_resp.status_code, 401)

    @patch("services.pronto_client.requests.request")
    def test_enquiry_works_without_package_id_and_logs_to_excel(self, mock_req):
        mock_req.return_value = _mock_response(200, {"success": True, "status": 200, "data": {"id": 99}})

        with override_settings(SUBMISSIONS_EXCEL_PATH=self.excel_path):
            resp = self.client.post(
                "/v1/user/enquiry/",
                {
                    "customer_name": "Ananya",
                    "customer_mobile": "+919876543210",
                    "service": "local",
                    "trip_type": "local",
                    "start_ts": "2026-12-30T10:00:00Z",
                    "start_location_address": "Vashi, Navi Mumbai",
                    "passengers": 2,
                    "luggage": 1,
                },
                format="json",
                **self.auth,
            )

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["data"]["id"], 99)
        forwarded = mock_req.call_args.kwargs["json"]
        self.assertNotIn("package_id", forwarded)
        self.assertNotIn("customer_name", forwarded)
        self.assertNotIn("customer_mobile", forwarded)
        self.assertNotIn("service", forwarded)

        rows = self._read_excel_rows()
        self.assertEqual(len(rows), 2)
        header, row = rows[0], rows[1]
        record = dict(zip(header, row))
        self.assertEqual(record["action"], "enquiry")
        self.assertEqual(record["status"], "success")
        self.assertEqual(record["provider_reference"], 99)
        self.assertEqual(record["customer_name"], "Ananya")
        self.assertEqual(record["customer_mobile"], "+919876543210")
        self.assertEqual(record["pickup_address"], "Vashi, Navi Mumbai")

    def test_booking_requires_package_id(self):
        resp = self.client.post(
            "/v1/user/booking/",
            {
                "start_ts": "2026-12-30T10:00:00Z",
                "start_location": {"address": "Mumbai Airport T2"},
            },
            format="json",
            **self.auth,
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn("package_id", resp.data["details"])

    @patch("services.pronto_client.requests.request")
    def test_booking_fetches_profile_fallback_and_appends_to_excel(self, mock_req):
        mock_req.side_effect = [
            _mock_response(200, {"success": True, "status": 200, "data": {"name": "Ravi", "mobile": "+919811112222"}}),
            _mock_response(200, {"success": True, "status": 200, "data": {"booking_id": 501}}),
        ]

        with override_settings(SUBMISSIONS_EXCEL_PATH=self.excel_path):
            resp = self.client.post(
                "/v1/user/booking/",
                {
                    "package_id": 12,
                    "package_name": "Airport Pickup Sedan",
                    "service": "airport",
                    "flight_number": "6E-123",
                    "start_ts": "2026-12-30T10:00:00Z",
                    "return_ts": "2026-12-30T18:00:00Z",
                    "start_location": {"address": "Mumbai Airport T2"},
                    "drop_location": {"address": "Vashi"},
                    "passengers": 3,
                    "luggage": 2,
                },
                format="json",
                **self.auth,
            )

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["data"]["booking_id"], 501)
        booking_call = mock_req.call_args_list[1].kwargs
        self.assertEqual(booking_call["url"], "https://prontocabs.in/app/__consumer/booking")
        self.assertNotIn("package_name", booking_call["json"])
        self.assertNotIn("flight_number", booking_call["json"])

        rows = self._read_excel_rows()
        self.assertEqual(len(rows), 2)
        record = dict(zip(rows[0], rows[1]))
        self.assertEqual(record["action"], "booking")
        self.assertEqual(record["status"], "success")
        self.assertEqual(record["provider_reference"], 501)
        self.assertEqual(record["customer_name"], "Ravi")
        self.assertEqual(record["customer_mobile"], "+919811112222")
        self.assertEqual(record["package_name"], "Airport Pickup Sedan")
        self.assertEqual(record["flight_number"], "6E-123")

    @patch("services.pronto_client.requests.request")
    def test_provider_error_still_logged_to_excel(self, mock_req):
        mock_req.return_value = _mock_response(400, {"success": False, "message": "Invalid package"})

        with override_settings(SUBMISSIONS_EXCEL_PATH=self.excel_path):
            resp = self.client.post(
                "/v1/user/booking/",
                {
                    "customer_name": "Ananya",
                    "customer_mobile": "+919876543210",
                    "package_id": 999,
                    "start_ts": "2026-12-30T10:00:00Z",
                    "start_location": {"address": "Mumbai Airport T2"},
                },
                format="json",
                **self.auth,
            )

        self.assertEqual(resp.status_code, 400)
        rows = self._read_excel_rows()
        self.assertEqual(len(rows), 2)
        record = dict(zip(rows[0], rows[1]))
        self.assertEqual(record["status"], "provider_error")
        self.assertEqual(record["provider_error"], "Invalid package")

    @patch("services.pronto_client.requests.request")
    def test_booking_history_forwards_offset(self, mock_req):
        mock_req.return_value = _mock_response(200, {"success": True, "status": 200, "data": []})

        resp = self.client.get("/v1/user/booking-history/?offset=10", **self.auth)

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(mock_req.call_args.kwargs["params"], {"offset": "10"})

    @patch("services.pronto_client.requests.request")
    def test_places_autocomplete_short_input_returns_empty(self, mock_req):
        resp = self.client.get("/v1/user/places/autocomplete/?input=mu")

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["data"], [])
        mock_req.assert_not_called()

    @patch("services.pronto_client.requests.request")
    def test_places_details_forwards_place_id(self, mock_req):
        mock_req.return_value = _mock_response(
            200,
            {"success": True, "status": 200, "data": {"placeId": "abc123", "latitude": 19.07, "longitude": 72.87}},
        )

        resp = self.client.get("/v1/user/places/details/?placeId=abc123")

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(mock_req.call_args.kwargs["params"], {"placeId": "abc123"})

    def test_places_details_missing_place_id(self):
        resp = self.client.get("/v1/user/places/details/")
        self.assertEqual(resp.status_code, 400)
