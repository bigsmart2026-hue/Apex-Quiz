"""Arena live question, answer, reveal, and scoring tests."""
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlmodel import select

from app.arena.models import ArenaAnswer, ArenaEvent, ArenaRoom
from app.arena.services import gameplay
from app.config.settings import get_settings


def _question(prompt: str, correct: str = "b") -> dict:
    return {
        "type": "mcq",
        "prompt": prompt,
        "options": [{"id": "a", "text": "Wrong"}, {"id": "b", "text": "Right"}],
        "correct_option_id": correct,
        "difficulty": "easy",
        "topic_tags": ["arena"],
        "explanation": "Because the second option is correct.",
    }


def _participant_headers(token: str) -> dict:
    return {"X-Arena-Participant": token}


async def _publish_quiz(client, headers: dict, questions: list[dict]) -> str:
    created = await client.post(
        "/api/arena/v1/quizzes",
        headers=headers,
        json={"title": "Gameplay Quiz", "questions": questions},
    )
    assert created.status_code == 201, created.text
    quiz_id = created.json()["data"]["id"]
    published = await client.post(
        f"/api/arena/v1/quizzes/{quiz_id}/publish", headers=headers
    )
    assert published.status_code == 200, published.text
    return quiz_id


async def _create_room(client, headers: dict, quiz_id: str, **overrides):
    body = {"quiz_id": quiz_id, **overrides}
    response = await client.post("/api/arena/v1/rooms", headers=headers, json=body)
    assert response.status_code == 201, response.text
    return response.json()["data"]


async def _join_room(client, pin: str, display_name: str):
    response = await client.post(
        "/api/arena/v1/rooms/join",
        json={"pin": pin, "display_name": display_name, "role": "player"},
    )
    assert response.status_code == 200, response.text
    return response.json()["data"]


@pytest.fixture(autouse=True)
def enable_arena(monkeypatch):
    monkeypatch.setattr(get_settings(), "ARENA_ENABLED", True)


@pytest.mark.asyncio
async def test_start_opens_question_and_host_advances_through_reveal(
    client, premium_auth_headers
):
    quiz_id = await _publish_quiz(
        client,
        premium_auth_headers,
        [_question("First question?"), _question("Second question?")],
    )
    session = await _create_room(client, premium_auth_headers, quiz_id)
    room = session["room"]
    host_header = _participant_headers(session["participant_token"])
    await _join_room(client, room["pin"], "Player One")

    started = await client.post(
        f"/api/arena/v1/rooms/{room['id']}/start", headers=host_header
    )
    assert started.status_code == 200, started.text
    started_data = started.json()["data"]
    assert started_data["status"] == "live"
    assert started_data["phase"] == "question"
    assert started_data["current_question_index"] == 0
    assert started_data["question"]["prompt"] == "First question?"
    assert len(started_data["question"]["options"]) == 2
    assert "correct_option_id" not in started.text

    revealed = await client.post(
        f"/api/arena/v1/rooms/{room['id']}/reveal", headers=host_header
    )
    assert revealed.status_code == 200, revealed.text
    revealed_data = revealed.json()["data"]
    assert revealed_data["phase"] == "reveal"
    assert revealed_data["reveal"]["correct_option_id"] == "b"
    assert revealed_data["reveal"]["explanation"]

    advanced = await client.post(
        f"/api/arena/v1/rooms/{room['id']}/next", headers=host_header
    )
    assert advanced.status_code == 200, advanced.text
    advanced_data = advanced.json()["data"]
    assert advanced_data["phase"] == "question"
    assert advanced_data["current_question_index"] == 1
    assert advanced_data["question"]["prompt"] == "Second question?"

    await client.post(f"/api/arena/v1/rooms/{room['id']}/reveal", headers=host_header)
    finished = await client.post(
        f"/api/arena/v1/rooms/{room['id']}/next", headers=host_header
    )
    assert finished.status_code == 200, finished.text
    assert finished.json()["data"]["status"] == "ended"
    assert finished.json()["data"]["phase"] == "ended"


@pytest.mark.asyncio
async def test_player_answer_is_locked_and_scores_on_reveal(
    client, premium_auth_headers, db_session
):
    quiz_id = await _publish_quiz(
        client, premium_auth_headers, [_question("What is right?")]
    )
    session = await _create_room(client, premium_auth_headers, quiz_id)
    room = session["room"]
    host_header = _participant_headers(session["participant_token"])
    guest = await _join_room(client, room["pin"], "Answerer")
    guest_header = _participant_headers(guest["participant_token"])

    await client.post(f"/api/arena/v1/rooms/{room['id']}/start", headers=host_header)

    answered = await client.post(
        f"/api/arena/v1/rooms/{room['id']}/answers",
        headers=guest_header,
        json={"selected_option_id": "b"},
    )
    assert answered.status_code == 200, answered.text
    answered_data = answered.json()["data"]
    assert answered_data["my_answer"]["selected_option_id"] == "b"
    assert answered_data["my_answer"]["is_correct"] is None
    assert answered_data["my_answer"]["points"] is None
    assert answered_data["answered_count"] == 1
    assert next(
        item for item in answered_data["participants"] if item["id"] == guest["participant"]["id"]
    )["score"] == 0

    duplicate = await client.post(
        f"/api/arena/v1/rooms/{room['id']}/answers",
        headers=guest_header,
        json={"selected_option_id": "a"},
    )
    assert duplicate.status_code == 409

    revealed = await client.post(
        f"/api/arena/v1/rooms/{room['id']}/reveal", headers=host_header
    )
    assert revealed.status_code == 200, revealed.text

    reloaded = await client.get(
        f"/api/arena/v1/rooms/{room['id']}", headers=guest_header
    )
    assert reloaded.status_code == 200, reloaded.text
    reloaded_data = reloaded.json()["data"]
    assert reloaded_data["my_answer"]["is_correct"] is True
    assert reloaded_data["my_answer"]["points"] > 0
    assert next(
        item for item in reloaded_data["participants"] if item["id"] == guest["participant"]["id"]
    )["score"] == reloaded_data["my_answer"]["points"]

    stored = (
        await db_session.execute(
            select(ArenaAnswer).where(
                ArenaAnswer.room_id == uuid.UUID(room["id"]),
                ArenaAnswer.question_index == 0,
            )
        )
    ).scalars().one()
    assert stored.selected_option_id == "b"
    assert stored.is_correct is True


@pytest.mark.asyncio
async def test_answers_close_and_auto_reveal_when_timer_expires(
    client, premium_auth_headers, db_session
):
    quiz_id = await _publish_quiz(
        client, premium_auth_headers, [_question("Tick tock?")]
    )
    session = await _create_room(client, premium_auth_headers, quiz_id)
    room = session["room"]
    host_header = _participant_headers(session["participant_token"])
    guest = await _join_room(client, room["pin"], "Late Player")
    guest_header = _participant_headers(guest["participant_token"])

    await client.post(f"/api/arena/v1/rooms/{room['id']}/start", headers=host_header)

    stored_room = await db_session.get(ArenaRoom, uuid.UUID(room["id"]))
    stored_room.question_ends_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db_session.add(stored_room)
    await db_session.commit()

    late = await client.post(
        f"/api/arena/v1/rooms/{room['id']}/answers",
        headers=guest_header,
        json={"selected_option_id": "b"},
    )
    assert late.status_code == 409

    event_types = await gameplay.auto_advance_if_due(db_session, stored_room.id)
    await db_session.commit()
    assert event_types == ["question.revealed"]

    reloaded = await client.get(
        f"/api/arena/v1/rooms/{room['id']}", headers=guest_header
    )
    assert reloaded.json()["data"]["phase"] == "reveal"


@pytest.mark.asyncio
async def test_auto_advance_opens_next_question_and_finishes_room(
    client, premium_auth_headers, db_session
):
    quiz_id = await _publish_quiz(
        client, premium_auth_headers, [_question("One?"), _question("Two?")]
    )
    session = await _create_room(
        client,
        premium_auth_headers,
        quiz_id,
        auto_advance=True,
        reveal_pause_seconds=0,
    )
    room = session["room"]
    host_header = _participant_headers(session["participant_token"])
    await _join_room(client, room["pin"], "Auto Player")
    await client.post(f"/api/arena/v1/rooms/{room['id']}/start", headers=host_header)

    stored_room = await db_session.get(ArenaRoom, uuid.UUID(room["id"]))
    stored_room.question_ends_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db_session.add(stored_room)
    await db_session.commit()

    assert await gameplay.auto_advance_if_due(db_session, stored_room.id) == [
        "question.revealed"
    ]
    await db_session.commit()

    stored_room = await db_session.get(ArenaRoom, uuid.UUID(room["id"]))
    stored_room.phase_ends_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db_session.add(stored_room)
    await db_session.commit()

    assert await gameplay.auto_advance_if_due(db_session, stored_room.id) == [
        "question.opened"
    ]
    await db_session.commit()
    stored_room = await db_session.get(ArenaRoom, uuid.UUID(room["id"]))
    assert stored_room.current_question_index == 1

    stored_room.question_ends_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db_session.add(stored_room)
    await db_session.commit()
    await gameplay.auto_advance_if_due(db_session, stored_room.id)
    await db_session.commit()

    stored_room = await db_session.get(ArenaRoom, uuid.UUID(room["id"]))
    stored_room.phase_ends_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db_session.add(stored_room)
    await db_session.commit()

    events = await gameplay.auto_advance_if_due(db_session, stored_room.id)
    await db_session.commit()
    assert events == ["room.ended"]

    final = await db_session.get(ArenaRoom, uuid.UUID(room["id"]))
    assert final.status == "ended"
    assert final.phase == "ended"

    result = await db_session.execute(
        select(ArenaEvent.event_type).where(
            ArenaEvent.room_id == uuid.UUID(room["id"])
        )
    )
    event_types = list(result.scalars().all())
    assert "question.opened" in event_types
    assert "question.revealed" in event_types
    assert "room.ended" in event_types

def _parse_ts(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


@pytest.mark.asyncio
async def test_pause_freezes_timers_and_resume_restores_remaining_time(
    client, premium_auth_headers, db_session
):
    quiz_id = await _publish_quiz(
        client, premium_auth_headers, [_question("Pause me?")]
    )
    session = await _create_room(client, premium_auth_headers, quiz_id)
    room = session["room"]
    host_header = _participant_headers(session["participant_token"])
    guest = await _join_room(client, room["pin"], "Paused Player")
    guest_header = _participant_headers(guest["participant_token"])

    started = await client.post(
        f"/api/arena/v1/rooms/{room['id']}/start", headers=host_header
    )
    assert started.status_code == 200, started.text
    original_end = _parse_ts(started.json()["data"]["question"]["ends_at"])

    paused = await client.post(
        f"/api/arena/v1/rooms/{room['id']}/pause", headers=host_header
    )
    assert paused.status_code == 200, paused.text
    assert paused.json()["data"]["status"] == "paused"
    assert paused.json()["data"]["phase"] == "question"

    blocked = await client.post(
        f"/api/arena/v1/rooms/{room['id']}/answers",
        headers=guest_header,
        json={"selected_option_id": "b"},
    )
    assert blocked.status_code == 409

    stored = await db_session.get(ArenaRoom, uuid.UUID(room["id"]))
    stored.updated_at = datetime.now(timezone.utc) - timedelta(seconds=12)
    db_session.add(stored)
    await db_session.commit()
    assert await gameplay.auto_advance_if_due(db_session, stored.id) == []

    resumed = await client.post(
        f"/api/arena/v1/rooms/{room['id']}/resume", headers=host_header
    )
    assert resumed.status_code == 200, resumed.text
    data = resumed.json()["data"]
    assert data["status"] == "live"
    assert data["phase"] == "question"
    refreshed_end = _parse_ts(data["question"]["ends_at"])
    assert (refreshed_end - original_end).total_seconds() >= 10

    answered = await client.post(
        f"/api/arena/v1/rooms/{room['id']}/answers",
        headers=guest_header,
        json={"selected_option_id": "b"},
    )
    assert answered.status_code == 200, answered.text


@pytest.mark.asyncio
async def test_cancel_room_skips_results(client, premium_auth_headers, db_session):
    quiz_id = await _publish_quiz(
        client, premium_auth_headers, [_question("Cancel me?")]
    )
    session = await _create_room(client, premium_auth_headers, quiz_id)
    room = session["room"]
    host_header = _participant_headers(session["participant_token"])
    guest = await _join_room(client, room["pin"], "Cancelled Player")
    guest_header = _participant_headers(guest["participant_token"])
    await client.post(f"/api/arena/v1/rooms/{room['id']}/start", headers=host_header)

    cancelled = await client.post(
        f"/api/arena/v1/rooms/{room['id']}/cancel", headers=host_header
    )
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["data"]["status"] == "cancelled"
    assert cancelled.json()["data"]["phase"] == "ended"

    results = await client.get(
        f"/api/arena/v1/rooms/{room['id']}/results", headers=guest_header
    )
    assert results.status_code == 409

    hosted = await client.get(
        f"/api/arena/v1/rooms/hosted/{room['id']}/results",
        headers=premium_auth_headers,
    )
    assert hosted.status_code == 409

    stored = await db_session.get(ArenaRoom, uuid.UUID(room["id"]))
    assert stored.ended_at is not None
    event = await db_session.execute(
        select(ArenaEvent.event_type).where(
            ArenaEvent.room_id == uuid.UUID(room["id"]),
            ArenaEvent.event_type == "room.cancelled",
        )
    )
    assert event.scalars().first() == "room.cancelled"
