"""Verify Firebase ID tokens without the heavy Admin SDK.

The frontend exchanges a Firebase ID token for a short-lived backend JWT.
We verify the token's RS256 signature against Google's cached public
certificates, then require the issuer/audience/expiry to match this project.
"""
import asyncio
import time
from typing import Any, Optional

import httpx
import jwt
from cryptography.x509 import load_pem_x509_certificate

from app.config.settings import get_settings


FIREBASE_CERT_URL = (
    "https://www.googleapis.com/robot/v1/metadata/x509/"
    "securetoken@system.gserviceaccount.com"
)
DEFAULT_CERT_TTL_SECONDS = 3600

_certs: dict[str, str] = {}
_certs_expire_at: float = 0.0
_certs_lock = asyncio.Lock()


class FirebaseAuthError(ValueError):
    """Raised when a Firebase ID token cannot be trusted."""

    def __init__(self, message: str, status_code: int = 401):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


async def _get_certificates() -> dict[str, str]:
    global _certs, _certs_expire_at

    now = time.time()
    if _certs and now < _certs_expire_at:
        return _certs

    async with _certs_lock:
        now = time.time()
        if _certs and now < _certs_expire_at:
            return _certs

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(FIREBASE_CERT_URL)
                response.raise_for_status()
                payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise FirebaseAuthError(
                "Could not verify Firebase token right now", status_code=503
            ) from exc

        if not isinstance(payload, dict) or not payload:
            raise FirebaseAuthError("Firebase certificate response was invalid", 503)

        ttl = DEFAULT_CERT_TTL_SECONDS
        cache_control = response.headers.get("cache-control", "")
        for part in cache_control.split(","):
            part = part.strip()
            if part.startswith("max-age="):
                try:
                    ttl = max(60, int(part.split("=", 1)[1]))
                except ValueError:
                    pass
                break

        _certs = payload
        _certs_expire_at = now + ttl
        return _certs


async def verify_firebase_id_token(id_token: str) -> dict[str, Any]:
    """Return verified Firebase claims or raise ``FirebaseAuthError``."""
    settings = get_settings()
    project_id = settings.FIREBASE_PROJECT_ID.strip()
    if not project_id:
        raise FirebaseAuthError(
            "Firebase authentication is not configured on the server",
            status_code=503,
        )
    if not id_token or len(id_token) > 8192:
        raise FirebaseAuthError("Invalid Firebase ID token")

    certificates = await _get_certificates()
    try:
        header = jwt.get_unverified_header(id_token)
    except jwt.InvalidTokenError as exc:
        raise FirebaseAuthError("Firebase ID token is invalid") from exc

    key_id = header.get("kid")
    if not isinstance(key_id, str) or key_id not in certificates:
        raise FirebaseAuthError("Firebase ID token signing key is unknown")

    certificate_pem = certificates[key_id]
    try:
        # Google publishes X.509 certificates, but PyJWT only accepts public
        # keys directly; convert the matching certificate first.
        public_key = load_pem_x509_certificate(certificate_pem.encode("utf-8")).public_key()
    except ValueError:
        public_key = certificate_pem

    try:
        claims = jwt.decode(
            id_token,
            public_key,
            algorithms=["RS256"],
            audience=project_id,
            issuer=f"https://securetoken.google.com/{project_id}",
            options={"require": ["exp", "iat", "sub", "aud", "iss"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise FirebaseAuthError("Firebase ID token has expired") from exc
    except (jwt.InvalidTokenError, jwt.InvalidKeyError) as exc:
        raise FirebaseAuthError("Firebase ID token is invalid") from exc

    subject = str(claims.get("sub") or "")
    if not subject or len(subject) > 128:
        raise FirebaseAuthError("Firebase ID token has no valid subject")
    if claims.get("email_verified") is not True:
        raise FirebaseAuthError("A verified email address is required")

    return claims


def firebase_user_payload(claims: dict[str, Any]) -> dict[str, Optional[str]]:
    """Normalize the claims we persist on the local user record."""
    email = str(claims.get("email") or "").strip().lower()
    return {
        "firebase_uid": str(claims.get("sub")),
        "email": email,
        "full_name": claims.get("name") or email.split("@", 1)[0] or "User",
    }
