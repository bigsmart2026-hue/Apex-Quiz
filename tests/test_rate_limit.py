"""Rate limiting middleware tests."""
import pytest
from fastapi import FastAPI
from httpx import AsyncClient, ASGITransport

import app.middleware.error_handling as middleware
from app.services.cache import rate_limit_cache


def _build_app() -> FastAPI:
    app = FastAPI()

    @app.get("/api/general")
    async def general():
        return {"ok": True}

    @app.get("/api/auth/login")
    async def auth_login():
        return {"ok": True}

    app.add_middleware(middleware.RateLimitMiddleware)
    return app


@pytest.mark.asyncio
async def test_rate_limit_buckets_are_independent(monkeypatch):
    """General traffic must not consume the smaller auth bucket."""
    monkeypatch.setattr(middleware.settings, "RATE_LIMIT_REQUESTS", 3)
    monkeypatch.setattr(middleware.settings, "RATE_LIMIT_AUTH_REQUESTS", 1)
    monkeypatch.setattr(middleware.settings, "RATE_LIMIT_AI_REQUESTS", 1)

    rate_limit_cache._local.clear()
    rate_limit_cache._redis_retry_at = float("inf")

    try:
        app = _build_app()
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            for _ in range(3):
                assert (await ac.get("/api/general")).status_code == 200
            assert (await ac.get("/api/general")).status_code == 429

            # Auth bucket is untouched by the exhausted general bucket.
            assert (await ac.get("/api/auth/login")).status_code == 200
            assert (await ac.get("/api/auth/login")).status_code == 429
    finally:
        rate_limit_cache._local.clear()
        rate_limit_cache._redis_retry_at = 0.0
