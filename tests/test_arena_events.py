"""Event Arena definition, publish, join, and result-claim tests."""
import uuid

import pytest
from sqlmodel import select

from app.arena.models import ArenaResultClaim
from app.config.settings import get_settings


def _question(prompt: str = "Event question?") -> dict:
    return {
        "type": "mcq",
        "prompt": prompt,
        "options": [{"id": "a", "text": "Wrong"}, {"id": "b", "text": "Right"}],
        "correct_option_id": "b",
        "difficulty": "easy",
        "topic_tags": ["event"],
        "explanation": "The second option is correct.",
    }


def _participant_headers(token: str) -> dict:
    return {"X-Arena-Participant": token}


async def _publish_quiz(
    client, headers: dict, questions: list[dict], title: str = "Event Quiz"
) -> str:
    created = await client.post(
        "/api/arena/v1/quizzes",
        headers=headers,
        json={"title": title, "questions": questions},
    )
    assert created.status_code == 201, created.text
    quiz_id = created.json()["data"]["id"]
    published = await client.post(
        f"/api/arena/v1/quizzes/{quiz_id}/publish", headers=headers
    )
    assert published.status_code == 200, published.text
    return quiz_id


async def _create_event(client, headers: dict, quiz_id: str, **overrides):
    body = {
        "title": "Friday Showdown",
        "quiz_id": quiz_id,
        "access_mode": "public",
        "display_mode": "big_screen",
        "settings": {"question_count": 1, "max_players": 100},
        **overrides,
    }
    return await client.post("/api/arena/v1/events", headers=headers, json=body)


async def _publish_event(client, headers: dict, event_id: str):
    response = await client.post(
        f"/api/arena/v1/events/{event_id}/publish", headers=headers
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


async def _join(
    client,
    pin: str,
    display_name: str,
    *,
    guest_id: str | None = None,
    invite_code: str | None = None,
    headers: dict | None = None,
):
    body = {"pin": pin, "display_name": display_name, "role": "player"}
    if guest_id is not None:
        body["guest_id"] = guest_id
    if invite_code is not None:
        body["invite_code"] = invite_code
    return await client.post(
        "/api/arena/v1/rooms/join", headers=headers, json=body
    )


@pytest.fixture(autouse=True)
def enable_arena(monkeypatch):
    monkeypatch.setattr(get_settings(), "ARENA_ENABLED", True)


@pytest.mark.asyncio
async def test_create_and_publish_public_event(client, premium_auth_headers):
    quiz_id = await _publish_quiz(
        client,
        premium_auth_headers,
        [_question("First?"), _question("Second?")],
    )

    created = await _create_event(client, premium_auth_headers, quiz_id)
    assert created.status_code == 201, created.text
    event = created.json()["data"]
    assert event["status"] == "draft"
    assert event["question_count"] == 1
    assert event["settings"]["max_players"] == 100

    published = await _publish_event(client, premium_auth_headers, event["id"])
    assert published["event"]["status"] == "lobby"
    assert published["event"]["pin"]
    assert published["event"]["room_id"]

    room = published["session"]["room"]
    assert room["mode"] == "event"
    assert room["status"] == "lobby"
    assert room["total_questions"] == 1
    assert room["settings"]["max_players"] == 100
    assert room["event"]["title"] == "Friday Showdown"
    assert room["event"]["display_mode"] == "big_screen"
    assert room["event"]["access_mode"] == "public"

    guest_id = str(uuid.uuid4())
    joined = await _join(client, room["pin"], "Event Guest", guest_id=guest_id)
    assert joined.status_code == 200, joined.text
    guest = joined.json()["data"]
    assert guest["room"]["event"]["title"] == "Friday Showdown"

    rejoined = await _join(client, room["pin"], "Event Guest Again", guest_id=guest_id)
    assert rejoined.status_code == 200, rejoined.text
    assert rejoined.json()["data"]["participant"]["id"] == guest["participant"]["id"]

    listed = await client.get(
        "/api/arena/v1/events", headers=premium_auth_headers
    )
    assert listed.status_code == 200, listed.text
    ids = [item["id"] for item in listed.json()["data"]["items"]]
    assert event["id"] in ids


@pytest.mark.asyncio
async def test_private_event_requires_invite_code(client, premium_auth_headers):
    quiz_id = await _publish_quiz(client, premium_auth_headers, [_question()])
    created = await _create_event(
        client, premium_auth_headers, quiz_id, access_mode="private"
    )
    assert created.status_code == 201, created.text
    event = created.json()["data"]
    invite_code = event["invite_code"]
    assert invite_code

    published = await _publish_event(client, premium_auth_headers, event["id"])
    pin = published["session"]["room"]["pin"]

    missing = await _join(client, pin, "No Code", guest_id=str(uuid.uuid4()))
    assert missing.status_code == 403, missing.text

    wrong = await _join(
        client,
        pin,
        "Wrong Code",
        guest_id=str(uuid.uuid4()),
        invite_code="ZZZZZZZZ",
    )
    assert wrong.status_code == 403, wrong.text

    allowed = await _join(
        client,
        pin,
        "Has Code",
        guest_id=str(uuid.uuid4()),
        invite_code=invite_code,
    )
    assert allowed.status_code == 200, allowed.text


@pytest.mark.asyncio
async def test_event_result_claim_awards_xp_once(
    client, premium_auth_headers, auth_headers, db_session
):
    quiz_id = await _publish_quiz(
        client,
        premium_auth_headers,
        [_question("Claim one?"), _question("Claim two?")],
    )
    created = await _create_event(
        client,
        premium_auth_headers,
        quiz_id,
        settings={"question_count": 2, "max_players": 50},
    )
    event = created.json()["data"]
    published = await _publish_event(client, premium_auth_headers, event["id"])
    room = published["session"]["room"]
    host_token = published["session"]["participant_token"]

    guest = await _join(
        client, room["pin"], "Claiming Guest", guest_id=str(uuid.uuid4())
    )
    assert guest.status_code == 200, guest.text
    guest_data = guest.json()["data"]
    guest_token = guest_data["participant_token"]
    guest_participant_id = guest_data["participant"]["id"]

    host_header = _participant_headers(host_token)
    started = await client.post(
        f"/api/arena/v1/rooms/{room['id']}/start", headers=host_header
    )
    assert started.status_code == 200, started.text

    async def answer(option_id: str):
        response = await client.post(
            f"/api/arena/v1/rooms/{room['id']}/answers",
            headers=_participant_headers(guest_token),
            json={"selected_option_id": option_id},
        )
        assert response.status_code == 200, response.text

    async def reveal_and_next():
        revealed = await client.post(
            f"/api/arena/v1/rooms/{room['id']}/reveal", headers=host_header
        )
        assert revealed.status_code == 200, revealed.text
        advanced = await client.post(
            f"/api/arena/v1/rooms/{room['id']}/next", headers=host_header
        )
        assert advanced.status_code == 200, advanced.text
        return advanced.json()["data"]

    await answer("b")
    await reveal_and_next()
    await answer("a")
    finished = await reveal_and_next()
    assert finished["status"] == "ended"

    claim_headers = {**auth_headers, **_participant_headers(guest_token)}
    first = await client.post(
        f"/api/arena/v1/events/{event['id']}/claim", headers=claim_headers
    )
    assert first.status_code == 200, first.text
    first_data = first.json()["data"]
    assert first_data["claimed"] is True
    assert first_data["already_claimed"] is False
    assert first_data["xp_awarded"] > 0
    assert first_data["participant_id"] == guest_participant_id
    assert first_data["results"]["status"] == "ended"

    detail = await client.get(
        f"/api/arena/v1/events/{event['id']}", headers=premium_auth_headers
    )
    assert detail.status_code == 200, detail.text
    assert detail.json()["data"]["status"] == "ended"

    second = await client.post(
        f"/api/arena/v1/events/{event['id']}/claim", headers=claim_headers
    )
    assert second.status_code == 200, second.text
    second_data = second.json()["data"]
    assert second_data["already_claimed"] is True
    assert second_data["xp_awarded"] == first_data["xp_awarded"]

    claims = (
        await db_session.execute(
            select(ArenaResultClaim).where(
                ArenaResultClaim.participant_id == uuid.UUID(guest_participant_id)
            )
        )
    ).scalars().all()
    assert len(claims) == 1


@pytest.mark.asyncio
async def test_free_event_limits_and_delete_rules(client, auth_headers):
    quiz_id = await _publish_quiz(client, auth_headers, [_question()])

    too_many_questions = await _create_event(
        client,
        auth_headers,
        quiz_id,
        settings={"question_count": 21, "max_players": 100},
    )
    assert too_many_questions.status_code == 403, too_many_questions.text

    too_many_players = await _create_event(
        client,
        auth_headers,
        quiz_id,
        settings={"question_count": 1, "max_players": 101},
    )
    assert too_many_players.status_code == 403, too_many_players.text

    created = await _create_event(
        client, auth_headers, quiz_id, settings={"question_count": 1}
    )
    assert created.status_code == 201, created.text
    event = created.json()["data"]

    deleted = await client.delete(
        f"/api/arena/v1/events/{event['id']}", headers=auth_headers
    )
    assert deleted.status_code == 200, deleted.text

    republished = await _create_event(
        client, auth_headers, quiz_id, settings={"question_count": 1}
    )
    published_event = republished.json()["data"]
    await _publish_event(client, auth_headers, published_event["id"])
    cannot_delete = await client.delete(
        f"/api/arena/v1/events/{published_event['id']}", headers=auth_headers
    )
    assert cannot_delete.status_code == 409, cannot_delete.text
