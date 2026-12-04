"""Arena room, lobby, and presence tests."""
import uuid
from typing import Optional

import pytest
from sqlalchemy import delete
from sqlmodel import select

from app.arena.models import ArenaEvent, ArenaParticipant, ArenaRoom
from app.arena.services.tokens import decode_participant_token, decode_ws_ticket
from app.auth.security import create_token_pair, hash_password
from app.config.settings import get_settings
from app.models.database import SubscriptionTier, User


def _question(prompt: str = "What is two plus two?", correct: str = "b") -> dict:
    return {
        "type": "mcq",
        "prompt": prompt,
        "options": [{"id": "a", "text": "3"}, {"id": "b", "text": "4"}],
        "correct_option_id": correct,
        "difficulty": "easy",
        "topic_tags": ["math"],
        "explanation": "Two plus two equals four.",
    }


def _headers(user: User) -> dict:
    tokens = create_token_pair(
        user_id=str(user.id),
        is_paid=user.is_paid,
        tier=user.tier.value,
        email=user.email,
        token_version=user.token_version or 0,
    )
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def _participant_headers(token: str) -> dict:
    return {"X-Arena-Participant": token}


async def _new_user(
    db_session, *, email: Optional[str] = None, is_paid: bool = False
) -> User:
    user = User(
        email=email or f"{uuid.uuid4()}@example.com",
        hashed_password=hash_password("testpassword123"),
        full_name="Room Test User",
        tier=SubscriptionTier.PREMIUM if is_paid else SubscriptionTier.FREE,
        is_paid=is_paid,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


async def _publish_quiz(client, headers: dict, title: str = "Room Quiz") -> str:
    created = await client.post(
        "/api/arena/v1/quizzes",
        headers=headers,
        json={"title": title, "questions": [_question()]},
    )
    assert created.status_code == 201
    quiz_id = created.json()["data"]["id"]
    published = await client.post(
        f"/api/arena/v1/quizzes/{quiz_id}/publish", headers=headers
    )
    assert published.status_code == 200
    return quiz_id


async def _create_room(client, headers: dict, quiz_id: str, **overrides):
    body = {"quiz_id": quiz_id, **overrides}
    response = await client.post("/api/arena/v1/rooms", headers=headers, json=body)
    assert response.status_code == 201, response.text
    return response.json()["data"]


async def _join_room(
    client,
    pin: str,
    display_name: str,
    *,
    role: str = "player",
    headers: Optional[dict] = None,
):
    return await client.post(
        "/api/arena/v1/rooms/join",
        headers=headers,
        json={"pin": pin, "display_name": display_name, "role": role},
    )


@pytest.fixture(autouse=True)
def enable_arena(monkeypatch):
    monkeypatch.setattr(get_settings(), "ARENA_ENABLED", True)


@pytest.mark.asyncio
async def test_create_room_guest_join_and_snapshot(client, auth_headers, db_session):
    await db_session.execute(delete(ArenaEvent))
    await db_session.execute(delete(ArenaParticipant))
    await db_session.execute(delete(ArenaRoom))
    await db_session.commit()

    quiz_id = await _publish_quiz(client, auth_headers)
    session = await _create_room(client, auth_headers, quiz_id)

    room = session["room"]
    host = session["participant"]
    assert room["status"] == "lobby"
    assert len(room["pin"]) == 6
    assert host["role"] == "host"
    assert session["participant_token"]
    assert session["ws_ticket"]

    participant_token = session["participant_token"]
    payload = decode_participant_token(participant_token)
    assert payload.sub == host["id"]
    assert str(payload.room_id) == room["id"]
    ws_payload = decode_ws_ticket(session["ws_ticket"])
    assert ws_payload.room_id == payload.room_id

    joined = await _join_room(client, room["pin"], "Guest One")
    assert joined.status_code == 200, joined.text
    guest_session = joined.json()["data"]
    assert guest_session["participant"]["role"] == "player"
    assert len(guest_session["room"]["participants"]) == 2
    assert "correct_option_id" not in joined.text
    assert "questions" not in guest_session["room"]

    duplicate = await _join_room(client, room["pin"], "Guest One")
    assert duplicate.status_code == 409

    guest_reload = await client.get(
        f"/api/arena/v1/rooms/{room['id']}",
        headers=_participant_headers(guest_session["participant_token"]),
    )
    assert guest_reload.status_code == 200
    assert guest_reload.json()["data"]["participants"][1]["display_name"] == "Guest One"

    ticket = await client.post(
        f"/api/arena/v1/rooms/{room['id']}/ticket",
        headers=_participant_headers(participant_token),
    )
    assert ticket.status_code == 200
    assert ticket.json()["data"]["ws_ticket"]


@pytest.mark.asyncio
async def test_lobby_lock_and_host_settings(client, auth_headers):
    quiz_id = await _publish_quiz(client, auth_headers, "Locked Lobby")
    session = await _create_room(client, auth_headers, quiz_id)
    room = session["room"]
    host_header = _participant_headers(session["participant_token"])

    locked = await client.patch(
        f"/api/arena/v1/rooms/{room['id']}/settings",
        headers=host_header,
        json={"lobby_locked": True, "time_multiplier_pct": 25},
    )
    assert locked.status_code == 200, locked.text
    assert locked.json()["data"]["lobby_locked"] is True
    assert locked.json()["data"]["settings"]["time_multiplier_pct"] == 25

    blocked = await _join_room(client, room["pin"], "Locked Out")
    assert blocked.status_code == 403

    unlocked = await client.patch(
        f"/api/arena/v1/rooms/{room['id']}/settings",
        headers=host_header,
        json={"lobby_locked": False},
    )
    assert unlocked.status_code == 200

    allowed = await _join_room(client, room["pin"], "Allowed Guest")
    assert allowed.status_code == 200


@pytest.mark.asyncio
async def test_start_requires_player_and_freezes_settings(client, auth_headers):
    quiz_id = await _publish_quiz(client, auth_headers, "Start Quiz")
    session = await _create_room(client, auth_headers, quiz_id)
    room = session["room"]
    host_header = _participant_headers(session["participant_token"])

    empty_start = await client.post(
        f"/api/arena/v1/rooms/{room['id']}/start", headers=host_header
    )
    assert empty_start.status_code == 409

    joined = await _join_room(client, room["pin"], "Player One")
    assert joined.status_code == 200

    started = await client.post(
        f"/api/arena/v1/rooms/{room['id']}/start", headers=host_header
    )
    assert started.status_code == 200, started.text
    assert started.json()["data"]["status"] == "live"
    assert started.json()["data"]["lobby_locked"] is True

    frozen = await client.patch(
        f"/api/arena/v1/rooms/{room['id']}/settings",
        headers=host_header,
        json={"question_timer_seconds": 30},
    )
    assert frozen.status_code == 409


@pytest.mark.asyncio
async def test_kick_leave_and_end_room(client, auth_headers):
    quiz_id = await _publish_quiz(client, auth_headers, "Presence Quiz")
    session = await _create_room(client, auth_headers, quiz_id)
    room = session["room"]
    host_header = _participant_headers(session["participant_token"])

    joined = await _join_room(client, room["pin"], "Kick Me")
    guest = joined.json()["data"]
    guest_header = _participant_headers(guest["participant_token"])

    kicked = await client.post(
        f"/api/arena/v1/rooms/{room['id']}/kick/{guest['participant']['id']}",
        headers=host_header,
    )
    assert kicked.status_code == 200, kicked.text
    assert kicked.json()["data"]["participants"][1]["status"] == "kicked"

    blocked = await client.get(
        f"/api/arena/v1/rooms/{room['id']}", headers=guest_header
    )
    assert blocked.status_code == 403

    second_join = await _join_room(client, room["pin"], "Leaver")
    leaver = second_join.json()["data"]
    left = await client.post(
        f"/api/arena/v1/rooms/{room['id']}/leave",
        headers=_participant_headers(leaver["participant_token"]),
    )
    assert left.status_code == 200
    assert left.json()["data"]["room_status"] == "lobby"

    ended = await client.post(
        f"/api/arena/v1/rooms/{room['id']}/end", headers=host_header
    )
    assert ended.status_code == 200
    assert ended.json()["data"]["status"] == "ended"


@pytest.mark.asyncio
async def test_free_room_limit_and_event_log(client, db_session):
    host = await _new_user(db_session, email=f"{uuid.uuid4()}@example.com")
    headers = _headers(host)
    await db_session.execute(delete(ArenaEvent))
    await db_session.execute(delete(ArenaParticipant))
    await db_session.execute(delete(ArenaRoom))
    await db_session.commit()

    first_quiz = await _publish_quiz(client, headers, "Limit One")
    first = await _create_room(client, headers, first_quiz)
    second_quiz = await _publish_quiz(client, headers, "Limit Two")
    blocked = await client.post(
        "/api/arena/v1/rooms", headers=headers, json={"quiz_id": second_quiz}
    )
    assert blocked.status_code == 403
    assert blocked.json()["detail"]["code"] == "TIER_LIMIT_EXCEEDED"

    host_header = _participant_headers(first["participant_token"])
    await client.post(
        f"/api/arena/v1/rooms/{first['room']['id']}/end", headers=host_header
    )
    allowed = await client.post(
        "/api/arena/v1/rooms", headers=headers, json={"quiz_id": second_quiz}
    )
    assert allowed.status_code == 201, allowed.text

    result = await db_session.execute(
        select(ArenaEvent).where(ArenaEvent.room_id == uuid.UUID(first["room"]["id"]))
    )
    event_types = [event.event_type for event in result.scalars().all()]
    assert "room.created" in event_types
    assert "room.ended" in event_types


@pytest.mark.asyncio
async def test_disconnected_presence_is_recorded(client, auth_headers, db_session):
    quiz_id = await _publish_quiz(client, auth_headers, "Presence State")
    session = await _create_room(client, auth_headers, quiz_id)
    joined = await _join_room(client, session["room"]["pin"], "Presence Player")
    participant_id = uuid.UUID(joined.json()["data"]["participant"]["id"])

    participant = await db_session.get(ArenaParticipant, participant_id)
    participant.status = "disconnected"
    db_session.add(participant)
    await db_session.commit()

    room = session["room"]
    assert room["status"] == "lobby"
    stored = await db_session.get(ArenaParticipant, participant_id)
    assert stored is not None
    assert stored.status == "disconnected"
