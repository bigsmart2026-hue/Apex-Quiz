"""Firebase ID token verification (X.509 certificate handling)."""
import datetime
import time
from types import SimpleNamespace

import jwt
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

import app.services.firebase_auth as firebase_auth


def _certificate(key: rsa.RSAPrivateKey) -> str:
    now = datetime.datetime.now(datetime.timezone.utc)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "securetoken")])
    certificate = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(minutes=1))
        .not_valid_after(now + datetime.timedelta(hours=1))
        .sign(key, hashes.SHA256())
    )
    return certificate.public_bytes(serialization.Encoding.PEM).decode("utf-8")


def _token(key: rsa.RSAPrivateKey, project_id: str, kid: str = "test-kid") -> str:
    now = int(time.time())
    return jwt.encode(
        {
            "sub": "firebase-user",
            "aud": project_id,
            "iss": f"https://securetoken.google.com/{project_id}",
            "iat": now,
            "exp": now + 3600,
            "email": "user@example.com",
            "email_verified": True,
        },
        key,
        algorithm="RS256",
        headers={"kid": kid},
    )


@pytest.mark.asyncio
async def test_verifies_token_signed_by_published_certificate(monkeypatch):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    project_id = "apex-test-project"

    async def fake_certificates():
        return {"test-kid": _certificate(key)}

    monkeypatch.setattr(firebase_auth, "get_settings", lambda: SimpleNamespace(FIREBASE_PROJECT_ID=project_id))
    monkeypatch.setattr(firebase_auth, "_get_certificates", fake_certificates)

    claims = await firebase_auth.verify_firebase_id_token(_token(key, project_id))

    assert claims["email_verified"] is True
    assert claims["sub"] == "firebase-user"


@pytest.mark.asyncio
async def test_rejects_unknown_signing_key(monkeypatch):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    project_id = "apex-test-project"

    async def fake_certificates():
        return {"other-kid": _certificate(key)}

    monkeypatch.setattr(firebase_auth, "get_settings", lambda: SimpleNamespace(FIREBASE_PROJECT_ID=project_id))
    monkeypatch.setattr(firebase_auth, "_get_certificates", fake_certificates)

    with pytest.raises(firebase_auth.FirebaseAuthError):
        await firebase_auth.verify_firebase_id_token(_token(key, project_id))
