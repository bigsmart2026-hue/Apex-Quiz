"""Database session management."""
import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator
from sqlmodel import SQLModel
from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from app.config.settings import get_settings


settings = get_settings()
logger = logging.getLogger(__name__)

# Convert sync URL to the async driver used by SQLAlchemy.
database_url = settings.DATABASE_URL
if database_url.startswith("postgres://"):
    database_url = database_url.replace("postgres://", "postgresql+asyncpg://", 1)
elif database_url.startswith("postgresql://"):
    database_url = database_url.replace("postgresql://", "postgresql+asyncpg://", 1)
# asyncpg expects `ssl=require`, not the libpq-style `sslmode=require`.
database_url = database_url.replace("sslmode=", "ssl=")

_is_sqlite = database_url.startswith("sqlite")

_engine_kwargs: dict = {
    "echo": settings.DEBUG,
    "pool_pre_ping": True,
}
if not _is_sqlite:
    _engine_kwargs.update({"pool_size": 5, "max_overflow": 10, "pool_recycle": 300})

engine = create_async_engine(database_url, **_engine_kwargs)

async_session_maker = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


_USER_COLUMNS = {
    "paystack_customer_id": "VARCHAR(255)",
    "paystack_subscription_id": "VARCHAR(255)",
    "paystack_email_token": "VARCHAR(255)",
    "paystack_reference": "VARCHAR(255)",
    "firebase_uid": "VARCHAR(128)",
    "token_version": "INTEGER NOT NULL DEFAULT 0",
    "is_verified": "BOOLEAN NOT NULL DEFAULT FALSE",
    "last_login": "TIMESTAMP",
}

_ARENA_ROOM_COLUMNS = {
    "phase": "VARCHAR(16) NOT NULL DEFAULT 'lobby'",
    "question_started_at": "TIMESTAMP",
    "question_ends_at": "TIMESTAMP",
    "question_revealed_at": "TIMESTAMP",
    "phase_ends_at": "TIMESTAMP",
}

_ARENA_PARTICIPANT_COLUMNS = {
    "nickname": "VARCHAR(32)",
    "guest_id": "VARCHAR(64)",
}


def _upgrade_schema(sync_conn) -> None:
    """Idempotently add Paystack columns to an existing users table.

    ``create_all`` never alters existing tables, so deployments that predate
    the Stripe -> Paystack rename would otherwise crash with "no such column".
    """
    inspector = inspect(sync_conn)
    if not inspector.has_table("users"):
        return

    existing = {column["name"] for column in inspector.get_columns("users")}
    for name, ddl_type in _USER_COLUMNS.items():
        if name not in existing:
            sync_conn.execute(
                text(f'ALTER TABLE users ADD COLUMN "{name}" {ddl_type}')
            )
            existing.add(name)

    if "firebase_uid" in existing:
        sync_conn.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS ix_users_firebase_uid "
                "ON users (firebase_uid) WHERE firebase_uid IS NOT NULL"
            )
        )

    if inspector.has_table("arena_rooms"):
        room_columns = {
            column["name"] for column in inspector.get_columns("arena_rooms")
        }
        for name, ddl_type in _ARENA_ROOM_COLUMNS.items():
            if name not in room_columns:
                sync_conn.execute(
                    text(f'ALTER TABLE arena_rooms ADD COLUMN "{name}" {ddl_type}')
                )
                room_columns.add(name)

    if inspector.has_table("arena_participants"):
        participant_columns = {
            column["name"]
            for column in inspector.get_columns("arena_participants")
        }
        for name, ddl_type in _ARENA_PARTICIPANT_COLUMNS.items():
            if name not in participant_columns:
                sync_conn.execute(
                    text(
                        f'ALTER TABLE arena_participants ADD COLUMN "{name}" '
                        f"{ddl_type}"
                    )
                )
                participant_columns.add(name)

        if "guest_id" in participant_columns:
            try:
                sync_conn.execute(
                    text(
                        "CREATE UNIQUE INDEX IF NOT EXISTS "
                        "uq_arena_participants_room_guest "
                        "ON arena_participants (room_id, guest_id) "
                        "WHERE guest_id IS NOT NULL"
                    )
                )
            except Exception:
                logger.warning(
                    "Could not create Arena guest unique index",
                    exc_info=True,
                )

    # Preserve identifiers from the old Stripe-named columns when present.
    if "stripe_customer_id" in existing:
        sync_conn.execute(
            text(
                "UPDATE users SET paystack_customer_id = stripe_customer_id "
                "WHERE paystack_customer_id IS NULL AND stripe_customer_id IS NOT NULL"
            )
        )
    if "stripe_subscription_id" in existing:
        sync_conn.execute(
            text(
                "UPDATE users SET paystack_subscription_id = stripe_subscription_id "
                "WHERE paystack_subscription_id IS NULL AND stripe_subscription_id IS NOT NULL"
            )
        )


async def init_db() -> None:
    """Initialize database tables and apply lightweight schema upgrades.

    When Arena is enabled against PostgreSQL, schema changes are owned by
    Alembic (run ``alembic upgrade head`` as a deploy step). SQLite remains on
    ``create_all`` so local development and the existing test suite keep
    working without a migration step.
    """
    if settings.ARENA_ENABLED and not _is_sqlite:
        logger.info(
            "Arena enabled: PostgreSQL schema is managed by Alembic; "
            "skipping create_all"
        )
        return

    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)
        await conn.run_sync(_upgrade_schema)


async def close_db() -> None:
    """Close database connections."""
    await engine.dispose()


@asynccontextmanager
async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """Get database session."""
    async with async_session_maker() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


# Dependency for FastAPI
async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency for database session."""
    async with get_session() as session:
        yield session