"""Arena retention cleanup for events, audit logs, and finished rooms."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.arena.models import (
    ArenaAnswer,
    ArenaAuditLog,
    ArenaEvent,
    ArenaParticipant,
    ArenaRoom,
)
from app.config.settings import get_settings


settings = get_settings()


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


async def purge_arena_retention(
    session: AsyncSession,
    *,
    now: datetime | None = None,
) -> dict[str, int]:
    current = now or _utcnow()
    counts = {
        "events": 0,
        "audit_logs": 0,
        "rooms": 0,
        "participants": 0,
        "answers": 0,
    }

    event_cutoff = current - timedelta(days=settings.ARENA_EVENT_RETENTION_DAYS)
    event_result = await session.execute(
        delete(ArenaEvent).where(ArenaEvent.created_at < event_cutoff)
    )
    counts["events"] = int(event_result.rowcount or 0)

    audit_cutoff = current - timedelta(days=settings.ARENA_AUDIT_RETENTION_DAYS)
    audit_result = await session.execute(
        delete(ArenaAuditLog).where(ArenaAuditLog.created_at < audit_cutoff)
    )
    counts["audit_logs"] = int(audit_result.rowcount or 0)

    results_days = int(settings.ARENA_RESULTS_RETENTION_DAYS)
    if results_days > 0:
        room_cutoff = current - timedelta(days=results_days)
        room_ids = list(
            (
                await session.execute(
                    select(ArenaRoom.id).where(
                        ArenaRoom.status.in_(("ended", "cancelled")),
                        ArenaRoom.ended_at.is_not(None),
                        ArenaRoom.ended_at < room_cutoff,
                    )
                )
            ).scalars().all()
        )
        if room_ids:
            answer_result = await session.execute(
                delete(ArenaAnswer).where(ArenaAnswer.room_id.in_(room_ids))
            )
            counts["answers"] = int(answer_result.rowcount or 0)

            room_event_result = await session.execute(
                delete(ArenaEvent).where(ArenaEvent.room_id.in_(room_ids))
            )
            counts["events"] += int(room_event_result.rowcount or 0)

            participant_result = await session.execute(
                delete(ArenaParticipant).where(
                    ArenaParticipant.room_id.in_(room_ids)
                )
            )
            counts["participants"] = int(participant_result.rowcount or 0)

            room_result = await session.execute(
                delete(ArenaRoom).where(ArenaRoom.id.in_(room_ids))
            )
            counts["rooms"] = int(room_result.rowcount or 0)

    return counts


__all__ = ["purge_arena_retention"]
