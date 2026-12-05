"""Grant premium access to a user by email.

Examples:
    python scripts/grant_premium.py --email user@example.com --dry-run
    python scripts/grant_premium.py --email user@example.com --days 3650
    python scripts/grant_premium.py --email user@example.com --database-url postgresql://...
"""
from __future__ import annotations

import argparse
import asyncio
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.models.database import SubscriptionTier, User


def _normalize_database_url(url: str) -> str:
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql+asyncpg://", 1)
    elif url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
    return url.replace("sslmode=", "ssl=")


def _resolve_database_url(explicit: Optional[str]) -> str:
    if explicit:
        return _normalize_database_url(explicit)
    from app.config.settings import get_settings

    return _normalize_database_url(get_settings().DATABASE_URL)


def _parse_expiry(args: argparse.Namespace) -> datetime:
    if args.expires:
        value = datetime.fromisoformat(args.expires.replace("Z", "+00:00"))
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
    return datetime.now(timezone.utc) + timedelta(days=args.days)


def _describe(user: User) -> str:
    expires = user.subscription_expires_at.isoformat() if user.subscription_expires_at else None
    return (
        f"id={user.id} email={user.email} tier={getattr(user.tier, 'name', user.tier)} "
        f"is_paid={user.is_paid} expires_at={expires} firebase_uid={user.firebase_uid}"
    )


async def grant(args: argparse.Namespace) -> int:
    database_url = _resolve_database_url(args.database_url)
    engine = create_async_engine(database_url, pool_pre_ping=True)
    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    expiry = _parse_expiry(args)

    try:
        async with session_maker() as session:
            result = await session.execute(
                select(User).where(func.lower(User.email) == args.email.strip().lower())
            )
            user = result.scalars().first()
            if user is None:
                print(f"No user found for email: {args.email}")
                return 2

            print("Before:", _describe(user))
            print(
                "Target:",
                f"tier=PREMIUM is_paid=True expires_at={expiry.isoformat()}",
            )
            if args.dry_run:
                print("Dry run only; no changes written.")
                return 0

            user.is_paid = True
            user.tier = SubscriptionTier.PREMIUM
            user.subscription_expires_at = expiry
            user.updated_at = datetime.now(timezone.utc)
            await session.commit()
            await session.refresh(user)
            print("After: ", _describe(user))
            return 0
    finally:
        await engine.dispose()


def main() -> int:
    parser = argparse.ArgumentParser(description="Grant premium access to a user by email.")
    parser.add_argument("--email", required=True, help="User email address")
    parser.add_argument(
        "--database-url",
        default=os.getenv("DATABASE_URL"),
        help="SQLAlchemy database URL (defaults to DATABASE_URL or local settings)",
    )
    parser.add_argument(
        "--days",
        type=int,
        default=3650,
        help="Days of premium access from now (default: 3650)",
    )
    parser.add_argument(
        "--expires",
        default=None,
        help="Explicit ISO-8601 expiry (overrides --days)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Show changes without writing")
    args = parser.parse_args()
    return asyncio.run(grant(args))


if __name__ == "__main__":
    sys.exit(main())
