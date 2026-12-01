"""Security utilities: password hashing, JWT tokens."""
from datetime import datetime, timezone, timedelta
from typing import Optional
import jwt
from passlib.context import CryptContext
from pydantic import BaseModel
from app.config.settings import get_settings


settings = get_settings()

# Password hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


class TokenPayload(BaseModel):
    """JWT token payload."""
    sub: str  # user id
    exp: int  # expiration timestamp
    iat: int  # issued at timestamp
    iss: str = ""
    aud: str = ""
    type: str = "access"  # access or refresh
    token_version: int = 0
    is_paid: bool = False
    tier: str = "free"
    email: Optional[str] = None


def hash_password(password: str) -> str:
    """Hash a password."""
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a password against its hash."""
    return pwd_context.verify(plain_password, hashed_password)


def _base_payload(user_id: str, token_type: str, token_version: int, expires: datetime) -> dict:
    now = datetime.now(timezone.utc)
    return {
        "sub": user_id,
        "exp": int(expires.timestamp()),
        "iat": int(now.timestamp()),
        "iss": settings.JWT_ISSUER,
        "aud": settings.JWT_AUDIENCE,
        "type": token_type,
        "token_version": int(token_version or 0),
    }


def create_access_token(
    user_id: str,
    is_paid: bool = False,
    tier: str = "free",
    email: Optional[str] = None,
    expires_delta: Optional[timedelta] = None,
    token_version: int = 0,
) -> str:
    """Create a JWT access token."""
    now = datetime.now(timezone.utc)
    expire = now + (expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES))
    payload = _base_payload(user_id, "access", token_version, expire)
    payload.update({"is_paid": is_paid, "tier": tier, "email": email})
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def create_refresh_token(
    user_id: str,
    expires_delta: Optional[timedelta] = None,
    token_version: int = 0,
) -> str:
    """Create a JWT refresh token."""
    now = datetime.now(timezone.utc)
    expire = now + (expires_delta or timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS))
    payload = _base_payload(user_id, "refresh", token_version, expire)
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def decode_token(token: str) -> TokenPayload:
    """Decode and validate a JWT token."""
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
            issuer=settings.JWT_ISSUER,
            audience=settings.JWT_AUDIENCE,
            options={"require": ["exp", "iat", "sub", "iss", "aud", "type"]},
        )
        return TokenPayload(**payload)
    except jwt.ExpiredSignatureError:
        raise ValueError("Token has expired")
    except jwt.InvalidTokenError as e:
        raise ValueError(f"Invalid token: {str(e)}")


def create_token_pair(
    user_id: str,
    is_paid: bool = False,
    tier: str = "free",
    email: Optional[str] = None,
    token_version: int = 0,
) -> dict[str, str]:
    """Create both access and refresh tokens."""
    return {
        "access_token": create_access_token(
            user_id, is_paid, tier, email, token_version=token_version
        ),
        "refresh_token": create_refresh_token(user_id, token_version=token_version),
        "token_type": "bearer",
    }
