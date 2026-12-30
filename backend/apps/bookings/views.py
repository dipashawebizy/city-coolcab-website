from __future__ import annotations

from typing import Any

from rest_framework import status
from rest_framework.views import APIView

from apps.bookings.serializers import (
    BookingCreateSerializer,
    EnquiryCreateSerializer,
)
from services.excel_logger import append_submission
from services.pronto_client import (
    call_provider,
    error_response,
    get_partner_code,
    proxy_to_response,
    require_bearer_token,
    success_response,
)


def _resolve_customer_identity(validated: dict[str, Any], *, partner_code: str, token: str) -> tuple[str, str]:
    """Use submitted name/mobile, or fall back to provider GET /user/profile."""
    name = str(validated.get("customer_name") or "").strip()
    mobile = str(validated.get("customer_mobile") or "").strip()
    if name and mobile:
        return name, mobile

    ok, _status, profile, _err = call_provider(
        "GET",
        "/user/profile",
        partner_code=partner_code,
        token=token,
    )
    if ok and isinstance(profile, dict):
        if not name:
            name = str(profile.get("name") or profile.get("full_name") or "").strip()
        if not mobile:
            mobile = str(profile.get("mobile") or profile.get("phone") or "").strip()
    return name, mobile


def _extract_reference(action: str, data: Any) -> Any:
    if not isinstance(data, dict):
        return ""
    if action == "booking":
        return data.get("booking_number") or data.get("booking_id") or ""
    return data.get("id") or data.get("enquiry_id") or ""


def _enrich_packages_payload(data: Any) -> Any:
    """Attach sorted unique vehicle `categories` alongside provider `packages`."""
    if not isinstance(data, dict):
        return data
    packages = data.get("packages")
    if not isinstance(packages, list):
        return data

    seen: dict[str, str] = {}
    for pkg in packages:
        if not isinstance(pkg, dict) or pkg.get("is_corporate"):
            continue
        car_model = pkg.get("car_model")
        raw_cat = pkg.get("category") or (car_model.get("category") if isinstance(car_model, dict) else "")
        category = str(raw_cat or "").strip()
        if category and category.lower() not in seen:
            seen[category.lower()] = category

    enriched = dict(data)
    enriched["categories"] = sorted(seen.values(), key=str.casefold)
    return enriched


class PackagesListView(APIView):
    """GET /v1/user/enquiry/packages/ -> provider GET /enquiry/packages (JWT)."""

    def get(self, request):
        token, auth_error = require_bearer_token(request)
        if auth_error:
            return auth_error
        partner_code = get_partner_code(request)
        return proxy_to_response(
            "GET",
            "/enquiry/packages",
            partner_code=partner_code,
            token=token,
            transform=_enrich_packages_payload,
        )


class EnquiryTermsView(APIView):
    """GET /v1/user/enquiry/terms/?trip_type=&car_category= -> provider GET /enquiry/terms (JWT)."""

    def get(self, request):
        token, auth_error = require_bearer_token(request)
        if auth_error:
            return auth_error
        trip_type = request.query_params.get("trip_type", "").strip()
        if not trip_type:
            return error_response("Query parameter 'trip_type' is required.", status.HTTP_400_BAD_REQUEST)

        params = {"trip_type": trip_type}
        car_category = request.query_params.get("car_category", "").strip()
        if car_category:
            params["car_category"] = car_category

        partner_code = get_partner_code(request)
        return proxy_to_response(
            "GET",
            "/enquiry/terms",
            partner_code=partner_code,
            token=token,
            params=params,
        )


class EnquiryCreateView(APIView):
    """POST /v1/user/enquiry/ -> provider POST /enquiry (JWT). No package_id required."""

    def post(self, request):
        token, auth_error = require_bearer_token(request)
        if auth_error:
            return auth_error

        serializer = EnquiryCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return error_response(
                "Invalid enquiry details.",
                status.HTTP_400_BAD_REQUEST,
                details=serializer.errors,
            )

        partner_code = get_partner_code(request)
        validated = serializer.validated_data
        provider_payload = serializer.to_provider_payload()
        customer_name, customer_mobile = _resolve_customer_identity(
            validated, partner_code=partner_code, token=token
        )

        ok, status_code, data, err = call_provider(
            "POST",
            "/enquiry",
            partner_code=partner_code,
            token=token,
            json_body=provider_payload,
        )
        start_loc = validated.get("start_location") or {}
        drop_loc = validated.get("drop_location") or {}
        append_submission(
            {
                "action": "enquiry",
                "status": "success" if ok else "provider_error",
                "provider_reference": _extract_reference("enquiry", data) if ok else "",
                "customer_name": customer_name,
                "customer_mobile": customer_mobile,
                "service": validated.get("service", ""),
                "trip_type": validated.get("trip_type", ""),
                "pickup_address": validated.get("start_location_address", ""),
                "drop_address": validated.get("drop_location_address", ""),
                "pickup_datetime": provider_payload.get("start_ts", ""),
                "return_datetime": provider_payload.get("return_ts", ""),
                "vehicle_category": validated.get("vehicle_category", ""),
                "package_id": validated.get("package_id") or "",
                "package_name": validated.get("package_name", ""),
                "estimated_fare": validated.get("estimated_fare") if validated.get("estimated_fare") is not None else "",
                "passengers": validated.get("passengers") if validated.get("passengers") is not None else "",
                "luggage": validated.get("luggage") if validated.get("luggage") is not None else "",
                "flight_number": validated.get("flight_number", ""),
                "notes": provider_payload.get("enquiry", ""),
                "pickup_lat": start_loc.get("latitude", ""),
                "pickup_lng": start_loc.get("longitude", ""),
                "drop_lat": drop_loc.get("latitude", ""),
                "drop_lng": drop_loc.get("longitude", ""),
                "partner_code": partner_code,
                "provider_error": "" if ok else (err or "Provider request failed."),
            }
        )
        if not ok:
            return error_response(err or "Provider request failed.", status_code)
        return success_response(data, status_code)


class BookingCreateView(APIView):
    """POST /v1/user/booking/ -> provider POST /booking (JWT). Requires package_id."""

    def post(self, request):
        token, auth_error = require_bearer_token(request)
        if auth_error:
            return auth_error

        serializer = BookingCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return error_response(
                "Invalid booking details.",
                status.HTTP_400_BAD_REQUEST,
                details=serializer.errors,
            )

        partner_code = get_partner_code(request)
        validated = serializer.validated_data
        provider_payload = serializer.to_provider_payload()
        customer_name, customer_mobile = _resolve_customer_identity(
            validated, partner_code=partner_code, token=token
        )

        ok, status_code, data, err = call_provider(
            "POST",
            "/booking",
            partner_code=partner_code,
            token=token,
            json_body=provider_payload,
        )
        start_loc = validated.get("start_location") or {}
        drop_loc = validated.get("drop_location") or {}
        append_submission(
            {
                "action": "booking",
                "status": "success" if ok else "provider_error",
                "provider_reference": _extract_reference("booking", data) if ok else "",
                "customer_name": customer_name,
                "customer_mobile": customer_mobile,
                "service": validated.get("service", ""),
                "trip_type": "",
                "pickup_address": start_loc.get("address", ""),
                "drop_address": drop_loc.get("address", ""),
                "pickup_datetime": provider_payload.get("start_ts", ""),
                "return_datetime": provider_payload.get("return_ts", ""),
                "vehicle_category": "",
                "package_id": validated.get("package_id", ""),
                "package_name": validated.get("package_name", ""),
                "estimated_fare": validated.get("estimated_fare") if validated.get("estimated_fare") is not None else "",
                "passengers": validated.get("passengers") if validated.get("passengers") is not None else "",
                "luggage": validated.get("luggage") if validated.get("luggage") is not None else "",
                "flight_number": validated.get("flight_number", ""),
                "notes": validated.get("notes", ""),
                "pickup_lat": start_loc.get("latitude", ""),
                "pickup_lng": start_loc.get("longitude", ""),
                "drop_lat": drop_loc.get("latitude", ""),
                "drop_lng": drop_loc.get("longitude", ""),
                "partner_code": partner_code,
                "provider_error": "" if ok else (err or "Provider request failed."),
            }
        )
        if not ok:
            return error_response(err or "Provider request failed.", status_code)
        return success_response(data, status_code)


class BookingHistoryView(APIView):
    """GET /v1/user/booking-history/?offset=0 -> provider GET /booking-history (JWT)."""

    def get(self, request):
        token, auth_error = require_bearer_token(request)
        if auth_error:
            return auth_error
        offset = request.query_params.get("offset", "0").strip() or "0"
        partner_code = get_partner_code(request)
        return proxy_to_response(
            "GET",
            "/booking-history",
            partner_code=partner_code,
            token=token,
            params={"offset": offset},
        )


class PlacesAutocompleteView(APIView):
    """GET /v1/user/places/autocomplete/?input= -> provider GET /places/autocomplete (Public)."""

    def get(self, request):
        query = request.query_params.get("input", "").strip()
        if not query:
            return error_response("Query parameter 'input' is required.", status.HTTP_400_BAD_REQUEST)
        if len(query) < 3:
            return success_response([], status.HTTP_200_OK)
        partner_code = get_partner_code(request)
        return proxy_to_response(
            "GET",
            "/places/autocomplete",
            partner_code=partner_code,
            params={"input": query},
        )


class PlacesDetailsView(APIView):
    """GET /v1/user/places/details/?placeId= -> provider GET /places/details (Public)."""

    def get(self, request):
        place_id = request.query_params.get("placeId", "").strip()
        if not place_id:
            return error_response("Query parameter 'placeId' is required.", status.HTTP_400_BAD_REQUEST)
        partner_code = get_partner_code(request)
        return proxy_to_response(
            "GET",
            "/places/details",
            partner_code=partner_code,
            params={"placeId": place_id},
        )
