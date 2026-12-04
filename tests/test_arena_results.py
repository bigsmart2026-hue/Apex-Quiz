"""Arena final results, recap, and rematch tests."""
import pytest

from app.arena.nicknames import NAIJA_NICKNAME_TIERS
from app.config.settings import get_settings


def _question(prompt: str) -> dict:
    return {
        "type": "mcq",
        "prompt": prompt,
        "options": [{"id": "a", "text": "Wrong"}, {"id": "b", "text": "Right"}],
        "correct_option_id": "b",
        "difficulty": "easy",
        "topic_tags": ["arena"],
        "explanation": "The second option is correct.",
    }


def _participant_headers(token: str) -> dict:
    return {"X-Arena-Participant": token}


async def _publish_quiz(client, headers: dict, questions: list[dict]) -> str:
    created = await client.post(
        "/api/arena/v1/quizzes",
        headers=headers,
        json={"title": "Results Quiz", "questions": questions},
    )
    assert created.status_code == 201, created.text
    quiz_id = created.json()["data"]["id"]
    published = await client.post(
        f"/api/arena/v1/quizzes/{quiz_id}/publish", headers=headers
    )
    assert published.status_code == 200, published.text
    return quiz_id


async def _create_room(client, headers: dict, quiz_id: str, **overrides):
    response = await client.post(
        "/api/arena/v1/rooms",
        headers=headers,
        json={"quiz_id": quiz_id, **overrides},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


async def _join_room(client, pin: str, display_name: str):
    response = await client.post(
        "/api/arena/v1/rooms/join",
        json={"pin": pin, "display_name": display_name, "role": "player"},
    )
    assert response.status_code == 200, response.text
    return response.json()["data"]


async def _answer(client, room_id: str, token: str, option_id: str) -> dict:
    response = await client.post(
        f"/api/arena/v1/rooms/{room_id}/answers",
        headers=_participant_headers(token),
        json={"selected_option_id": option_id},
    )
    assert response.status_code == 200, response.text
    return response.json()["data"]


async def _play_to_end(client, room: dict, host_token: str, player_token: str) -> None:
    host_header = _participant_headers(host_token)
    started = await client.post(
        f"/api/arena/v1/rooms/{room['id']}/start", headers=host_header
    )
    assert started.status_code == 200, started.text

    await _answer(client, room["id"], player_token, "b")
    revealed = await client.post(
        f"/api/arena/v1/rooms/{room['id']}/reveal", headers=host_header
    )
    assert revealed.status_code == 200, revealed.text
    opened = await client.post(
        f"/api/arena/v1/rooms/{room['id']}/next", headers=host_header
    )
    assert opened.status_code == 200, opened.text

    await _answer(client, room["id"], player_token, "a")
    revealed = await client.post(
        f"/api/arena/v1/rooms/{room['id']}/reveal", headers=host_header
    )
    assert revealed.status_code == 200, revealed.text
    finished = await client.post(
        f"/api/arena/v1/rooms/{room['id']}/next", headers=host_header
    )
    assert finished.status_code == 200, finished.text
    assert finished.json()["data"]["status"] == "ended"


@pytest.fixture(autouse=True)
def enable_arena(monkeypatch):
    monkeypatch.setattr(get_settings(), "ARENA_ENABLED", True)


@pytest.mark.asyncio
async def test_results_include_standings_recap_and_viewer_answers(
    client, premium_auth_headers
):
    quiz_id = await _publish_quiz(
        client,
        premium_auth_headers,
        [_question("First result?"), _question("Second result?")],
    )
    session = await _create_room(client, premium_auth_headers, quiz_id)
    room = session["room"]
    host_token = session["participant_token"]
    guest = await _join_room(client, room["pin"], "Result Player")
    player_token = guest["participant_token"]

    await _play_to_end(client, room, host_token, player_token)

    results = await client.get(
        f"/api/arena/v1/rooms/{room['id']}/results",
        headers=_participant_headers(player_token),
    )
    assert results.status_code == 200, results.text
    data = results.json()["data"]
    assert data["room_id"] == room["id"]
    assert data["status"] == "ended"
    assert len(data["standings"]) == 1
    player = data["standings"][0]
    assert player["participant_id"] == guest["participant"]["id"]
    assert player["rank"] == 1
    assert player["score"] > 0
    assert player["answered_count"] == 2
    assert player["correct_count"] == 1
    assert player["nickname"] in NAIJA_NICKNAME_TIERS["no_wahala"]
    assert data["my_rank"] == 1
    assert len(data["my_answers"]) == 2
    assert data["my_answers"][0]["is_correct"] is True
    assert data["my_answers"][1]["is_correct"] is False
    assert len(data["questions"]) == 2
    assert data["questions"][0]["correct_option_id"] == "b"
    assert data["questions"][0]["correct_option_text"] == "Right"
    assert data["questions"][0]["correct_count"] == 1

    hosted = await client.get(
        f"/api/arena/v1/rooms/hosted/{room['id']}/results",
        headers=premium_auth_headers,
    )
    assert hosted.status_code == 200, hosted.text
    hosted_data = hosted.json()["data"]
    assert hosted_data["my_answers"] == []
    assert hosted_data["my_rank"] is None
    assert hosted_data["standings"][0]["score"] == player["score"]


@pytest.mark.asyncio
async def test_results_require_ended_room_and_room_host(
    client, premium_auth_headers, auth_headers
):
    quiz_id = await _publish_quiz(
        client, premium_auth_headers, [_question("Not finished?")]
    )
    session = await _create_room(client, premium_auth_headers, quiz_id)
    room = session["room"]
    guest = await _join_room(client, room["pin"], "Early Bird")

    before_end = await client.get(
        f"/api/arena/v1/rooms/{room['id']}/results",
        headers=_participant_headers(guest["participant_token"]),
    )
    assert before_end.status_code == 409

    hosted_before_end = await client.get(
        f"/api/arena/v1/rooms/hosted/{room['id']}/results",
        headers=premium_auth_headers,
    )
    assert hosted_before_end.status_code == 409

    await client.post(
        f"/api/arena/v1/rooms/{room['id']}/end",
        headers=_participant_headers(session["participant_token"]),
    )
    other_host = await client.get(
        f"/api/arena/v1/rooms/hosted/{room['id']}/results",
        headers=auth_headers,
    )
    assert other_host.status_code == 404


@pytest.mark.asyncio
async def test_rematch_creates_fresh_lobby_with_copied_settings(
    client, premium_auth_headers
):
    quiz_id = await _publish_quiz(
        client, premium_auth_headers, [_question("Rematch question?")]
    )
    session = await _create_room(
        client,
        premium_auth_headers,
        quiz_id,
        auto_advance=True,
        question_timer_seconds=20,
        reveal_pause_seconds=3,
        time_multiplier_pct=25,
    )
    room = session["room"]
    host_header = _participant_headers(session["participant_token"])
    await client.post(f"/api/arena/v1/rooms/{room['id']}/start", headers=host_header)
    ended = await client.post(
        f"/api/arena/v1/rooms/{room['id']}/end", headers=host_header
    )
    assert ended.status_code == 200, ended.text

    rematch = await client.post(
        f"/api/arena/v1/rooms/hosted/{room['id']}/rematch",
        headers=premium_auth_headers,
    )
    assert rematch.status_code == 201, rematch.text
    data = rematch.json()["data"]
    new_room = data["room"]
    assert new_room["id"] != room["id"]
    assert new_room["pin"] != room["pin"]
    assert new_room["status"] == "lobby"
    assert new_room["phase"] == "lobby"
    assert new_room["title"] == room["title"]
    assert new_room["total_questions"] == room["total_questions"]
    assert new_room["settings"]["auto_advance"] is True
    assert new_room["settings"]["question_timer_seconds"] == 20
    assert new_room["settings"]["reveal_pause_seconds"] == 3
    assert new_room["settings"]["time_multiplier_pct"] == 25
    assert data["participant"]["role"] == "host"
    assert data["participant_token"]

    old_room = await client.get(
        f"/api/arena/v1/rooms/{room['id']}", headers=host_header
    )
    assert old_room.json()["data"]["status"] == "ended"

    not_finished = await client.post(
        f"/api/arena/v1/rooms/hosted/{new_room['id']}/rematch",
        headers=premium_auth_headers,
    )
    assert not_finished.status_code == 409
