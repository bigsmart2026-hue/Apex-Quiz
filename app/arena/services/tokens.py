"""Signed Arena participant and WebSocket tickets."""
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

import jwt
from pydantic import BaseModel

from app.config.settings import get_settings


settings = get_settings()

PARTICIPANT_TOKEN_TYPE = "arena_participant"
WS_TICKET_TYPE = "arena_ws"


class ArenaTokenPayload(BaseModel):
    """Decoded participant token payload."""

    sub: str
    room_id: uuid.UUID
    role: str
    display_name: str = ""
    guest_id: Optional[str] = None
    exp: int
    iat: int
    iss: str = ""
    aud: str = ""
    type: str


def _encode(payload: dict, expires: datetime) -> str:
    now = datetime.now(timezone.utc)
    body = {
        **payload,
        "iss": settings.JWT_ISSUER,
        "aud": settings.JWT_AUDIENCE,
        "iat": int(now.timestamp()),
        "exp": int(expires.timestamp()),
    }
    return jwt.encode(body, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def create_participant_token(
    *,
    participant_id: uuid.UUID,
    room_id: uuid.UUID,
    role: str,
    display_name: str,
    guest_id: Optional[str] = None,
    expires_delta: Optional[timedelta] = None,
) -> str:
    """Create the long-lived token used for room REST actions."""
    expires = datetime.now(timezone.utc) + (
        expires_delta or timedelta(hours=settings.ARENA_GUEST_SESSION_TTL_HOURS)
    )
    return _encode(
        {
            "sub": str(participant_id),
            "room_id": str(room_id),
            "role": role,
            "display_name": display_name,
            "guest_id": guest_id,
            "type": PARTICIPANT_TOKEN_TYPE,
        },
        expires,
    )


def create_ws_ticket(
    *,
    participant_id: uuid.UUID,
    room_id: uuid.UUID,
    role: str,
    display_name: str,
    guest_id: Optional[str] = None,
    expires_delta: Optional[timedelta] = None,
) -> str:
    """Create a short-lived ticket for the WebSocket handshake."""
    expires = datetime.now(timezone.utc) + (
        expires_delta or timedelta(seconds=settings.ARENA_WS_TICKET_TTL_SECONDS)
    )
    return _encode(
        {
            "sub": str(participant_id),
            "room_id": str(room_id),
            "role": role,
            "display_name": display_name,
            "guest_id": guest_id,
            "type": WS_TICKET_TYPE,
        },
        expires,
    )


def _decode(token: str, expected_type: str) -> ArenaTokenPayload:
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
            issuer=settings.JWT_ISSUER,
            audience=settings.JWT_AUDIENCE,
            options={"require": ["exp", "iat", "sub", "iss", "aud", "type"]},
        )
        decoded = ArenaTokenPayload(**payload)
    except jwt.ExpiredSignatureError:
        raise ValueError("Arena token has expired")
    except (jwt.InvalidTokenError, ValueError, TypeError) as exc:
        raise ValueError(f"Invalid Arena token: {exc}")

    if decoded.type != expected_type:
        raise ValueError("Unexpected Arena token type")
    return decoded


def decode_participant_token(token: str) -> ArenaTokenPayload:
    """Validate a room action token."""
    return _decode(token, PARTICIPANT_TOKEN_TYPE)


def decode_ws_ticket(token: str) -> ArenaTokenPayload:
    """Validate a WebSocket handshake ticket."""
    return _decode(token, WS_TICKET_TYPE)


__all__ = [
    "ArenaTokenPayload",
    "create_participant_token",
    "create_ws_ticket",
    "decode_participant_token",
    "decode_ws_ticket",
]
