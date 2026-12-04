"""Arena foundation smoke tests."""
import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi import HTTPException
from httpx import ASGITransport, AsyncClient

from app.arena.deps import require_arena_enabled
from app.arena.realtime.app import app as realtime_app
from app.config.settings import get_settings


def test_arena_settings_defaults():
    settings = get_settings()
    assert settings.ARENA_MAX_SPECTATORS == 200
    assert settings.ARENA_BASE_POINTS == 100
    assert settings.ARENA_SPEED_BONUS_MAX == 50
    assert settings.ARENA_ANSWER_GRACE_MS == 250
    assert settings.ARENA_LEASE_HEARTBEAT_SECONDS < settings.ARENA_LEASE_TTL_SECONDS


def test_alembic_has_single_head():
    script = ScriptDirectory.from_config(Config("alembic.ini"))
    assert len(script.get_heads()) == 1


@pytest.mark.asyncio
async def test_arena_health_is_mounted(client):
    response = await client.get("/api/arena/v1/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["service"] == "arena-api"
    assert "enabled" in payload


@pytest.mark.asyncio
async def test_realtime_health_is_available():
    async with AsyncClient(
        transport=ASGITransport(app=realtime_app), base_url="http://test"
    ) as client:
        response = await client.get("/health")
    assert response.status_code == 200
    assert response.json()["service"] == "arena-realtime"


def test_require_arena_enabled_rejects_when_disabled(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "ARENA_ENABLED", False)
    with pytest.raises(HTTPException) as exc_info:
        require_arena_enabled()
    assert exc_info.value.status_code == 404


def test_require_arena_enabled_allows_when_enabled(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "ARENA_ENABLED", True)
    assert require_arena_enabled() is None
