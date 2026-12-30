from __future__ import annotations

import logging
import re
from typing import Any

import requests
from django.conf import settings
from rest_framework import status as http_status
from rest_framework.response import Response

logger = logging.getLogger(__name__)

_SECRET_KEYS = {
    "otp",
    "token",
    "access",
    "access_token",
    "refresh",
    "refresh_token",
    "refreshToken",
    "authorization",
    "apiKey",
    "password",
}

_E164_RE = re.compile(r"^\+[1-9]\d{7,14}$")
_TEN_DIGIT_RE = re.compile(r"^\d{10}$")


def redact_secrets(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            k: ("[redacted]" if k in _SECRET_KEYS else redact_secrets(v))
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [redact_secrets(item) for item in value]
    return value


def normalize_indian_mobile(raw: str) -> str:
    """Normalize a 10-digit Indian mobile number or E.164 string to E.164."""
    cleaned = re.sub(r"[\s\-()]+", "", (raw or "").strip())
    if _E164_RE.match(cleaned):
        return cleaned
    if _TEN_DIGIT_RE.match(cleaned):
        return f"+91{cleaned}"
    if cleaned.startswith("91") and len(cleaned) == 12 and cleaned.isdigit():
        return f"+{cleaned}"
    return cleaned


def get_partner_code(request, explicit: str | None = None) -> str:
    candidate = (
        explicit
        or request.headers.get("X-Partner-Code")
        or settings.PRONTO_PARTNER_CODE
    )
    return candidate.strip().lower()


def extract_bearer_token(request) -> str | None:
    auth_header = request.headers.get("Authorization", "").strip()
    if not auth_header:
        return None
    parts = auth_header.split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    token = parts[1].strip()
    return token or None


def error_response(message: str, status_code: int = http_status.HTTP_400_BAD_REQUEST, details: Any = None) -> Response:
    body: dict[str, Any] = {
        "success": False,
        "status": status_code,
        "message": message,
    }
    if details is not None:
        body["details"] = details
    return Response(body, status=status_code)


def success_response(data: Any, status_code: int = http_status.HTTP_200_OK) -> Response:
    return Response(
        {
            "success": True,
            "status": status_code,
            "data": data,
        },
        status=status_code,
    )


def require_bearer_token(request) -> tuple[str | None, Response | None]:
    token = extract_bearer_token(request)
    if not token:
        return None, error_response(
            "Authentication required. Provide Authorization: Bearer <access_token>.",
            http_status.HTTP_401_UNAUTHORIZED,
        )
    return token, None


def normalize_auth_tokens(data: Any) -> Any:
    """Ensure consistent `access` and `refresh` keys alongside upstream fields."""
    if not isinstance(data, dict):
        return data
    normalized = dict(data)
    access = (
        normalized.get("access")
        or normalized.get("access_token")
        or normalized.get("token")
    )
    refresh = (
        normalized.get("refresh")
        or normalized.get("refresh_token")
        or normalized.get("refreshToken")
    )
    if access:
        normalized["access"] = access
    if refresh:
        normalized["refresh"] = refresh
    return normalized


def _extract_error_message(payload: Any, fallback_status: int) -> str:
    if isinstance(payload, dict):
        for key in ("message", "error", "detail"):
            val = payload.get(key)
            if isinstance(val, str) and val.strip():
                return val.strip()
        nested = payload.get("data")
        if isinstance(nested, dict):
            for key in ("message", "error", "detail"):
                val = nested.get(key)
                if isinstance(val, str) and val.strip():
                    return val.strip()
    if isinstance(payload, str) and payload.strip():
        return payload.strip()[:300]
    return f"Provider API returned HTTP {fallback_status}."


def call_provider(
    method: str,
    path: str,
    *,
    partner_code: str,
    token: str | None = None,
    params: dict[str, Any] | None = None,
    json_body: dict[str, Any] | None = None,
) -> tuple[bool, int, Any, str | None]:
    """Send an HTTP request to the configured Pronto consumer BFF API.

    Returns `(ok, status_code, data_or_raw, error_message)`.
    """
    base_url = settings.PRONTO_API_BASE_URL.rstrip("/")
    url = f"{base_url}/{path.lstrip('/')}"

    headers = {
        "Accept": "application/json",
        "X-Partner-Code": partner_code,
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if json_body is not None:
        headers["Content-Type"] = "application/json"

    try:
        resp = requests.request(
            method=method.upper(),
            url=url,
            headers=headers,
            params=params,
            json=json_body,
            timeout=settings.PRONTO_TIMEOUT_SECONDS,
        )
    except requests.Timeout:
        logger.warning("Provider timeout: %s %s", method, path)
        return False, http_status.HTTP_504_GATEWAY_TIMEOUT, None, "Provider API timed out. Please try again."
    except requests.RequestException as exc:
        logger.warning("Provider request failed: %s %s (%s)", method, path, exc.__class__.__name__)
        return False, http_status.HTTP_502_BAD_GATEWAY, None, "Could not reach the provider API."

    try:
        body = resp.json()
    except ValueError:
        body = resp.text

    logger.debug(
        "Provider %s %s -> %s (req=%s)",
        method,
        path,
        resp.status_code,
        redact_secrets(json_body),
    )

    if resp.status_code >= 400:
        return False, resp.status_code, body, _extract_error_message(body, resp.status_code)

    if isinstance(body, dict) and body.get("success") is False:
        err_status = body.get("status") if isinstance(body.get("status"), int) else resp.status_code
        return False, err_status, body, _extract_error_message(body, err_status)

    data = body.get("data") if isinstance(body, dict) and "data" in body else body
    return True, resp.status_code, data, None


def proxy_to_response(
    method: str,
    path: str,
    *,
    partner_code: str,
    token: str | None = None,
    params: dict[str, Any] | None = None,
    json_body: dict[str, Any] | None = None,
    transform=None,
) -> Response:
    ok, status_code, data, err = call_provider(
        method,
        path,
        partner_code=partner_code,
        token=token,
        params=params,
        json_body=json_body,
    )
    if not ok:
        return error_response(err or "Provider request failed.", status_code)
    if transform is not None:
        data = transform(data)
    return success_response(data, status_code)
