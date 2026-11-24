"""Conservative browser security headers for the SPA and API."""
from typing import Callable

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from app.config.settings import get_settings


settings = get_settings()

CSP = (
    "default-src 'self'; "
    "script-src 'self' https://apis.google.com https://www.gstatic.com "
    "https://js.paystack.co; "
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
    "font-src 'self' https://fonts.gstatic.com data:; "
    "img-src 'self' data: blob: https:; "
    "connect-src 'self' https://*.googleapis.com https://*.firebaseio.com "
    "wss://*.firebaseio.com https://firestore.googleapis.com "
    "https://identitytoolkit.googleapis.com https://securetoken.googleapis.com "
    "https://api.paystack.co; "
    "frame-src 'self' https://*.firebaseapp.com https://accounts.google.com "
    "https://checkout.paystack.com; "
    "worker-src 'self' blob:; "
    "object-src 'none'; base-uri 'self'; "
    "form-action 'self' https://checkout.paystack.com; "
    "frame-ancestors 'none'"
)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attach headers that mitigate clickjacking, sniffing, and XSS."""

    def __init__(self, app: ASGIApp):
        super().__init__(app)

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        response = await call_next(request)

        if not settings.ENABLE_SECURITY_HEADERS:
            return response

        response.headers.setdefault("Content-Security-Policy", CSP)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy",
            "camera=(), microphone=(), geolocation=(), payment=(self)",
        )
        # Allow OAuth popups used by Firebase/Google sign-in.
        response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin-allow-popups")
        response.headers.setdefault("Cross-Origin-Resource-Policy", "same-site")

        if settings.ENVIRONMENT.lower() in {"production", "prod"}:
            response.headers.setdefault(
                "Strict-Transport-Security",
                f"max-age={settings.HSTS_MAX_AGE}; includeSubDomains; preload",
            )
        return response
