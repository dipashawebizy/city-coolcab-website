from fnmatch import fnmatch

from django.conf import settings
from django.http import HttpResponse


class CorsMiddleware:
    """Minimal dependency-free CORS middleware for local and production frontend integration."""

    ALLOWED_METHODS = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
    ALLOWED_HEADERS = "Accept, Authorization, Content-Type, X-Partner-Code"

    def __init__(self, get_response):
        self.get_response = get_response

    def _allowed_origin(self, origin: str | None) -> str | None:
        if not origin:
            return None
        normalized = origin.rstrip("/")
        configured = settings.CORS_ALLOWED_ORIGINS
        if "*" in configured:
            return origin
        for pattern in configured:
            if fnmatch(normalized, pattern.rstrip("/")):
                return origin
        return None

    def __call__(self, request):
        origin = request.headers.get("Origin")
        allow_origin = self._allowed_origin(origin)

        if request.method == "OPTIONS" and allow_origin:
            response = HttpResponse(status=204)
        else:
            response = self.get_response(request)

        if allow_origin:
            response["Access-Control-Allow-Origin"] = allow_origin
            response["Access-Control-Allow-Methods"] = self.ALLOWED_METHODS
            response["Access-Control-Allow-Headers"] = self.ALLOWED_HEADERS
            response["Vary"] = "Origin"
        return response
