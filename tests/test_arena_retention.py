"""Arena retention cleanup tests."""
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select

from app.arena.models import ArenaAuditLog, ArenaEvent, ArenaParticipant, ArenaRoom
from app.arena.services.retention import purge_arena_retention
from app.config.settings import get_settings


def _question(prompt: str = "Retention question?") -> dict:
    return {
        "type": "mcq",
        "prompt": prompt,
        "options": [{"id": "a", "text": "Wrong"}, {"id": "b", "text": "Right"}],
        "correct_option_id": "b",
        "difficulty": "easy",
        "topic_tags": ["retention"],
        "explanation": "The second option is correct.",
    }


def _participant_headers(token: str) -> dict:
    return {"X-Arena-Participant": token}


@pytest.fixture(autouse=True)
def enable_arena(monkeypatch):
    monkeypatch.setattr(get_settings(), "ARENA_ENABLED", True)


@pytest.mark.asyncio
async def test_retention_purges_old_events_audits_and_finished_rooms(
    client, premium_auth_headers, db_session
):
    created = await client.post(
        "/api/arena/v1/quizzes",
        headers=premium_auth_headers,
        json={"title": "Retention Quiz", "questions": [_question()]},
    )
    assert created.status_code == 201, created.text
    quiz_id = created.json()["data"]["id"]
    published = await client.post(
        f"/api/arena/v1/quizzes/{quiz_id}/publish",
        headers=premium_auth_headers,
    )
    assert published.status_code == 200, published.text

    session = await client.post(
        "/api/arena/v1/rooms",
        headers=premium_auth_headers,
        json={"quiz_id": quiz_id},
    )
    assert session.status_code == 201, session.text
    room = session.json()["data"]["room"]
    host_header = _participant_headers(
        session.json()["data"]["participant_token"]
    )
    ended = await client.post(
        f"/api/arena/v1/rooms/{room['id']}/end", headers=host_header
    )
    assert ended.status_code == 200, ended.text

    old = datetime.now(timezone.utc) - timedelta(days=40)
    stored_room = await db_session.get(ArenaRoom, uuid.UUID(room["id"]))
    assert stored_room is not None
    stored_room.ended_at = old
    stored_room.updated_at = old
    db_session.add(stored_room)
    db_session.add(
        ArenaEvent(
            room_id=stored_room.id,
            event_type="old.event",
            payload={},
            created_at=old,
        )
    )
    db_session.add(
        ArenaAuditLog(
            actor_user_id=None,
            action="old.audit",
            target_type="arena_room",
            target_id=str(stored_room.id),
            details={},
            created_at=old - timedelta(days=400),
        )
    )
    await db_session.commit()
    room_uuid = stored_room.id

    counts = await purge_arena_retention(db_session)
    await db_session.commit()
    db_session.expire_all()

    assert counts["rooms"] == 1
    assert counts["participants"] >= 1
    assert counts["audit_logs"] >= 1
    assert await db_session.get(ArenaRoom, room_uuid) is None

    participant_count = await db_session.scalar(
        select(func.count())
        .select_from(ArenaParticipant)
        .where(ArenaParticipant.room_id == room_uuid)
    )
    event_count = await db_session.scalar(
        select(func.count())
        .select_from(ArenaEvent)
        .where(ArenaEvent.room_id == room_uuid)
    )
    audit_count = await db_session.scalar(
        select(func.count())
        .select_from(ArenaAuditLog)
        .where(ArenaAuditLog.action == "old.audit")
    )
    assert participant_count == 0
    assert event_count == 0
    assert audit_count == 0
