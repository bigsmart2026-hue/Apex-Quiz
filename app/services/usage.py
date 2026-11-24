"""Atomic monthly AI usage accounting."""
from datetime import datetime, timezone

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config.settings import get_settings
from app.models.database import User


class QuotaExceededError(Exception):
    """Raised when a user has exhausted the monthly generation quota."""

    def __init__(self, limit: int, used: int):
        super().__init__("Monthly generation quota exceeded")
        self.limit = limit
        self.used = used


def question_limit_for(user: User) -> int:
    settings = get_settings()
    return settings.PREMIUM_QUESTION_MAX if user.is_paid else settings.FREE_QUESTION_MAX


def reset_usage_if_needed(user: User) -> None:
    """Roll the monthly counter over without waiting for a background job."""
    now = datetime.now(timezone.utc)
    last = user.last_usage_reset
    if last is not None and last.tzinfo is None:
        last = last.replace(tzinfo=timezone.utc)
    if last is None or last.year != now.year or last.month != now.month:
        user.questions_generated_this_month = 0
        user.last_usage_reset = now


def ensure_quota_available(user: User, amount: int, limit: int) -> None:
    """Cheap pre-flight check before an expensive AI/PDF call."""
    reset_usage_if_needed(user)
    used = int(user.questions_generated_this_month or 0)
    if amount > 0 and used + amount > limit:
        raise QuotaExceededError(limit=limit, used=used)


async def consume_quota(
    session: AsyncSession,
    user: User,
    amount: int,
    limit: int,
) -> None:
    """Atomically reserve usage so concurrent requests cannot bypass the cap."""
    if amount <= 0:
        return

    reset_usage_if_needed(user)
    session.add(user)
    await session.flush()

    result = await session.execute(
        update(User)
        .where(
            User.id == user.id,
            User.questions_generated_this_month + amount <= limit,
        )
        .values(
            questions_generated_this_month=User.questions_generated_this_month + amount
        )
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        await session.refresh(user)
        raise QuotaExceededError(
            limit=limit,
            used=int(user.questions_generated_this_month or 0),
        )

    await session.refresh(user)
