"""Monthly Arena AI generation quota accounting."""
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.arena.models import ArenaUsage


class ArenaQuotaExceeded(Exception):
    """Raised when the caller has used all Arena AI generations this month."""

    def __init__(self, limit: int, used: int):
        super().__init__("Arena AI generation quota exceeded")
        self.limit = limit
        self.used = used


def current_period() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


async def consume_generation(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    limit: int,
) -> ArenaUsage:
    """Reserve one generation slot for the current calendar month."""
    period = current_period()
    result = await session.execute(
        select(ArenaUsage)
        .where(ArenaUsage.user_id == user_id, ArenaUsage.period == period)
        .with_for_update()
    )
    usage = result.scalars().first()
    if usage is None:
        usage = ArenaUsage(user_id=user_id, period=period, generations_used=0)
        session.add(usage)
        await session.flush()

    used = int(usage.generations_used or 0)
    if used >= limit:
        raise ArenaQuotaExceeded(limit=limit, used=used)

    usage.generations_used = used + 1
    usage.updated_at = _utcnow()
    session.add(usage)
    await session.flush()
    return usage


async def refund_generation(session: AsyncSession, *, user_id: uuid.UUID) -> None:
    """Return a reserved slot after a terminal generation failure."""
    period = current_period()
    result = await session.execute(
        select(ArenaUsage).where(
            ArenaUsage.user_id == user_id, ArenaUsage.period == period
        )
    )
    usage = result.scalars().first()
    if usage is None:
        return
    usage.generations_used = max(0, int(usage.generations_used or 0) - 1)
    usage.updated_at = _utcnow()
    session.add(usage)


async def record_generated_questions(
    session: AsyncSession, *, user_id: uuid.UUID, count: int
) -> None:
    if count <= 0:
        return
    period = current_period()
    result = await session.execute(
        select(ArenaUsage).where(
            ArenaUsage.user_id == user_id, ArenaUsage.period == period
        )
    )
    usage = result.scalars().first()
    if usage is None:
        usage = ArenaUsage(user_id=user_id, period=period)
        session.add(usage)
        await session.flush()
    usage.questions_generated = int(usage.questions_generated or 0) + count
    usage.updated_at = _utcnow()
    session.add(usage)
