"""Arena generation worker.

Run with::

    python -m app.arena.workers.runner

Use ``--once`` to process all currently queued jobs and exit. The worker polls
the durable ``arena_generation_jobs`` table; the API only enqueues work.
"""
import asyncio
import logging
import sys
import time

from app.arena.services.jobs import run_once
from app.arena.services.retention import purge_arena_retention
from app.config.settings import get_settings
from app.models.session import async_session_maker


logger = logging.getLogger(__name__)
RETENTION_SWEEP_SECONDS = 60 * 60


async def run_cleanup() -> dict[str, int]:
    async with async_session_maker() as session:
        try:
            counts = await purge_arena_retention(session)
            await session.commit()
        except Exception:
            await session.rollback()
            raise
    if any(counts.values()):
        logger.info("Arena retention cleanup: %s", counts)
    return counts


async def run_forever() -> None:
    settings = get_settings()
    if not settings.ARENA_ENABLED:
        logger.warning("Arena worker exiting: ARENA_ENABLED is false")
        return

    logger.info("Arena worker started")
    last_cleanup = 0.0
    try:
        while True:
            processed = await run_once()
            now = time.monotonic()
            if now - last_cleanup >= RETENTION_SWEEP_SECONDS:
                try:
                    await run_cleanup()
                except Exception:
                    logger.exception("Arena retention cleanup failed")
                last_cleanup = now
            await asyncio.sleep(1 if processed else 3)
    except asyncio.CancelledError:
        logger.info("Arena worker stopped")


def main() -> None:
    settings = get_settings()
    logging.basicConfig(
        level=getattr(logging, settings.LOG_LEVEL),
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )
    if "--once" in sys.argv:
        processed = asyncio.run(run_once())
        cleanup = asyncio.run(run_cleanup())
        logger.info(
            "Arena worker processed %s job(s); cleanup=%s",
            processed,
            cleanup,
        )
        return
    asyncio.run(run_forever())


if __name__ == "__main__":
    main()
