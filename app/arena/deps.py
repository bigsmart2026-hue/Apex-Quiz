"""Shared Arena FastAPI dependencies."""
import uuid
from typing import Optional

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.arena.models import ArenaParticipant
from app.arena.services.tokens import decode_participant_token
from app.config.settings import get_settings
from app.models.session import get_db_session


def require_arena_enabled() -> None:
    """Hide Arena endpoints unless the feature flag is enabled."""
    if not get_settings().ARENA_ENABLED:
        raise HTTPException(status_code=404, detail="Arena is not enabled")


async def get_arena_participant(
    token: Optional[str] = Header(default=None, alias="X-Arena-Participant"),
    session: AsyncSession = Depends(get_db_session),
) -> ArenaParticipant:
    """Resolve the room participant from a signed Arena participant token."""
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Arena participant token required",
        )
    try:
        payload = decode_participant_token(token)
        participant_id = uuid.UUID(payload.sub)
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Arena participant token",
        )

    participant = await session.get(ArenaParticipant, participant_id)
    if participant is None or participant.room_id != payload.room_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Arena participant session not found",
        )
    if participant.status in {"kicked", "left"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Arena participant session is no longer active",
        )
    return participant


async def require_arena_host(
    participant: ArenaParticipant = Depends(get_arena_participant),
) -> ArenaParticipant:
    """Require the resolved participant to be the room host."""
    if participant.role != "host":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the host can perform this action",
        )
    return participant


__all__ = [
    "require_arena_enabled",
    "get_arena_participant",
    "require_arena_host",
]
