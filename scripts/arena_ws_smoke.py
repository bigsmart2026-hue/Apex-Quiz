"""Repeatable Arena REST + WebSocket smoke test.

Start the API and realtime gateway, then run:

    python scripts/arena_ws_smoke.py

For a self-contained run against temporary SQLite servers:

    python scripts/run_arena_ws_smoke.py
"""
import argparse
import asyncio
import json
import time
import uuid

import httpx
import websockets


def participant_headers(token: str) -> dict:
    return {"X-Arena-Participant": token}


async def wait_for(client: httpx.AsyncClient, url: str, headers: dict | None = None):
    deadline = time.monotonic() + 45
    last_error = None
    while time.monotonic() < deadline:
        try:
            response = await client.get(url, headers=headers)
            if response.status_code == 200:
                return response
            last_error = f"{response.status_code}: {response.text}"
        except Exception as exc:
            last_error = repr(exc)
        await asyncio.sleep(0.25)
    raise RuntimeError(f"Timed out waiting for {url}: {last_error}")


async def collect_events(ws, label: str) -> list[str]:
    events: list[str] = []
    deadline = time.monotonic() + 35
    while time.monotonic() < deadline:
        try:
            raw = await asyncio.wait_for(ws.recv(), timeout=1)
        except asyncio.TimeoutError:
            continue
        message = json.loads(raw)
        events.append(message["type"])
        if message["type"] == "room.ended":
            return events
    raise RuntimeError(f"{label} did not receive room.ended: {events}")


async def wait_for_question(
    client: httpx.AsyncClient,
    arena_base: str,
    room_id: str,
    token: str,
    index: int,
):
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        response = await client.get(
            f"{arena_base}/rooms/{room_id}",
            headers=participant_headers(token),
        )
        response.raise_for_status()
        snapshot = response.json()["data"]
        if snapshot["status"] == "ended":
            return snapshot
        if (
            snapshot["phase"] == "question"
            and snapshot["current_question_index"] == index
        ):
            return snapshot
        await asyncio.sleep(0.4)
    raise RuntimeError(f"Question {index} did not open")


async def run_smoke(api_base: str, ws_url: str) -> dict:
    arena_base = f"{api_base}/arena/v1"
    async with httpx.AsyncClient(timeout=30) as client:
        await wait_for(client, f"{api_base}/health")
        await wait_for(client, ws_url.replace("ws://", "http://").split("/ws/")[0] + "/health")

        email = f"arena-smoke-{uuid.uuid4().hex[:10]}@example.com"
        registered = await client.post(
            f"{api_base}/auth/register",
            json={
                "email": email,
                "password": "smokepassword123",
                "full_name": "Arena Smoke",
            },
        )
        registered.raise_for_status()
        auth = {
            "Authorization": f"Bearer {registered.json()['data']['access_token']}"
        }

        questions = [
            {
                "type": "mcq",
                "prompt": f"Smoke question {index + 1}?",
                "options": [
                    {"id": "a", "text": "Wrong"},
                    {"id": "b", "text": "Right"},
                ],
                "correct_option_id": "b",
                "difficulty": "easy",
                "topic_tags": ["smoke"],
                "explanation": "B is correct.",
            }
            for index in range(2)
        ]
        created = await client.post(
            f"{arena_base}/quizzes",
            headers=auth,
            json={"title": "Live Smoke Battle", "questions": questions},
        )
        created.raise_for_status()
        quiz_id = created.json()["data"]["id"]
        published = await client.post(
            f"{arena_base}/quizzes/{quiz_id}/publish",
            headers=auth,
        )
        published.raise_for_status()

        room_response = await client.post(
            f"{arena_base}/rooms",
            headers=auth,
            json={
                "quiz_id": quiz_id,
                "auto_advance": True,
                "question_timer_seconds": 5,
                "reveal_pause_seconds": 1,
            },
        )
        room_response.raise_for_status()
        session = room_response.json()["data"]
        room = session["room"]
        host_token = session["participant_token"]

        joined = await client.post(
            f"{arena_base}/rooms/join",
            json={
                "pin": room["pin"],
                "display_name": "Smoke Player",
                "role": "player",
            },
        )
        joined.raise_for_status()
        guest = joined.json()["data"]
        guest_token = guest["participant_token"]
        guest_id = guest["participant"]["id"]

        tickets = []
        for token in (host_token, guest_token):
            response = await client.post(
                f"{arena_base}/rooms/{room['id']}/ticket",
                headers=participant_headers(token),
            )
            response.raise_for_status()
            tickets.append(response.json()["data"]["ws_ticket"])

        async with (
            websockets.connect(f"{ws_url}?ticket={tickets[0]}") as host_ws,
            websockets.connect(f"{ws_url}?ticket={tickets[1]}") as guest_ws,
        ):
            async def drive() -> dict:
                await asyncio.sleep(0.8)
                started = await client.post(
                    f"{arena_base}/rooms/{room['id']}/start",
                    headers=participant_headers(host_token),
                )
                started.raise_for_status()

                await wait_for_question(
                    client, arena_base, room["id"], guest_token, 0
                )
                first = await client.post(
                    f"{arena_base}/rooms/{room['id']}/answers",
                    headers=participant_headers(guest_token),
                    json={"selected_option_id": "b"},
                )
                first.raise_for_status()
                assert first.json()["data"]["my_answer"]["is_correct"] is None

                await wait_for_question(
                    client, arena_base, room["id"], guest_token, 1
                )
                second = await client.post(
                    f"{arena_base}/rooms/{room['id']}/answers",
                    headers=participant_headers(guest_token),
                    json={"selected_option_id": "b"},
                )
                second.raise_for_status()

                deadline = time.monotonic() + 20
                while time.monotonic() < deadline:
                    response = await client.get(
                        f"{arena_base}/rooms/{room['id']}",
                        headers=participant_headers(guest_token),
                    )
                    response.raise_for_status()
                    if response.json()["data"]["status"] == "ended":
                        return response.json()["data"]
                    await asyncio.sleep(0.4)
                raise RuntimeError("Room did not finish")

            host_events, guest_events, final_snapshot = await asyncio.gather(
                collect_events(host_ws, "host"),
                collect_events(guest_ws, "guest"),
                drive(),
            )

        participant_results = await client.get(
            f"{arena_base}/rooms/{room['id']}/results",
            headers=participant_headers(guest_token),
        )
        participant_results.raise_for_status()
        results = participant_results.json()["data"]

        hosted_results = await client.get(
            f"{arena_base}/rooms/hosted/{room['id']}/results", headers=auth
        )
        hosted_results.raise_for_status()

        rematch = await client.post(
            f"{arena_base}/rooms/hosted/{room['id']}/rematch", headers=auth
        )
        rematch.raise_for_status()
        new_room = rematch.json()["data"]["room"]

        for events in (host_events, guest_events):
            for event_type in ("question.opened", "question.revealed", "room.ended"):
                assert event_type in events, (event_type, events)

        assert final_snapshot["status"] == "ended"
        assert results["standings"][0]["participant_id"] == guest_id
        assert results["standings"][0]["score"] > 0
        assert results["standings"][0]["nickname"]
        assert len(results["my_answers"]) == 2
        assert results["my_answers"][0]["is_correct"] is True
        assert len(results["questions"]) == 2
        assert (
            hosted_results.json()["data"]["standings"][0]["score"]
            == results["standings"][0]["score"]
        )
        assert new_room["status"] == "lobby"
        assert new_room["pin"] != room["pin"]

        player_email = f"arena-event-{uuid.uuid4().hex[:10]}@example.com"
        player_registered = await client.post(
            f"{api_base}/auth/register",
            json={
                "email": player_email,
                "password": "smokepassword123",
                "full_name": "Event Player",
            },
        )
        player_registered.raise_for_status()
        player_auth = {
            "Authorization": f"Bearer {player_registered.json()['data']['access_token']}"
        }

        event_created = await client.post(
            f"{arena_base}/events",
            headers=auth,
            json={
                "title": "Smoke Event Arena",
                "description": "End-to-end event smoke",
                "category": "Smoke",
                "quiz_id": quiz_id,
                "access_mode": "private",
                "display_mode": "big_screen",
                "settings": {
                    "question_timer_seconds": 5,
                    "auto_advance": False,
                    "reveal_pause_seconds": 1,
                    "question_count": 2,
                    "answering_mode": "together",
                },
            },
        )
        event_created.raise_for_status()
        event = event_created.json()["data"]
        assert event["status"] == "draft"
        assert event["invite_code"]

        event_published = await client.post(
            f"{arena_base}/events/{event['id']}/publish", headers=auth
        )
        event_published.raise_for_status()
        event_publish = event_published.json()["data"]
        event_room = event_publish["session"]["room"]
        event_host_token = event_publish["session"]["participant_token"]
        assert event_publish["event"]["status"] == "lobby"
        assert event_publish["event"]["pin"] == event_room["pin"]
        assert f"code={event['invite_code']}" in event_publish["event"]["join_path"]

        bad_join = await client.post(
            f"{arena_base}/rooms/join",
            json={
                "pin": event_room["pin"],
                "display_name": "Wrong Code",
                "role": "player",
                "guest_id": f"guest{uuid.uuid4().hex}",
                "invite_code": "WRONGCODE",
            },
        )
        assert bad_join.status_code != 200

        event_guest_id = f"guest{uuid.uuid4().hex}"
        event_join = await client.post(
            f"{arena_base}/rooms/join",
            json={
                "pin": event_room["pin"],
                "display_name": "Event Player",
                "role": "player",
                "guest_id": event_guest_id,
                "invite_code": event["invite_code"],
            },
        )
        event_join.raise_for_status()
        event_session = event_join.json()["data"]
        event_guest_token = event_session["participant_token"]
        event_participant_id = event_session["participant"]["id"]

        event_rejoin = await client.post(
            f"{arena_base}/rooms/join",
            json={
                "pin": event_room["pin"],
                "display_name": "Event Player",
                "role": "player",
                "guest_id": event_guest_id,
                "invite_code": event["invite_code"],
            },
        )
        event_rejoin.raise_for_status()
        assert (
            event_rejoin.json()["data"]["participant"]["id"]
            == event_participant_id
        )

        started_event = await client.post(
            f"{arena_base}/rooms/{event_room['id']}/start",
            headers=participant_headers(event_host_token),
        )
        started_event.raise_for_status()

        for index in range(2):
            await wait_for_question(
                client, arena_base, event_room["id"], event_guest_token, index
            )
            answer = await client.post(
                f"{arena_base}/rooms/{event_room['id']}/answers",
                headers=participant_headers(event_guest_token),
                json={"selected_option_id": "b"},
            )
            answer.raise_for_status()

            revealed = await client.post(
                f"{arena_base}/rooms/{event_room['id']}/reveal",
                headers=participant_headers(event_host_token),
            )
            revealed.raise_for_status()

            advanced = await client.post(
                f"{arena_base}/rooms/{event_room['id']}/next",
                headers=participant_headers(event_host_token),
            )
            advanced.raise_for_status()

        event_deadline = time.monotonic() + 20
        while time.monotonic() < event_deadline:
            response = await client.get(
                f"{arena_base}/rooms/{event_room['id']}",
                headers=participant_headers(event_guest_token),
            )
            response.raise_for_status()
            if response.json()["data"]["status"] == "ended":
                break
            await asyncio.sleep(0.4)
        else:
            raise RuntimeError("Event room did not finish")

        claim = await client.post(
            f"{arena_base}/events/{event['id']}/claim",
            headers={**player_auth, **participant_headers(event_guest_token)},
        )
        claim.raise_for_status()
        claim_data = claim.json()["data"]
        assert claim_data["already_claimed"] is False
        assert claim_data["xp_awarded"] > 0
        assert claim_data["participant_id"] == event_participant_id

        claim_again = await client.post(
            f"{arena_base}/events/{event['id']}/claim",
            headers={**player_auth, **participant_headers(event_guest_token)},
        )
        claim_again.raise_for_status()
        assert claim_again.json()["data"]["already_claimed"] is True
        assert claim_again.json()["data"]["xp_awarded"] == claim_data["xp_awarded"]

        event_detail = await client.get(
            f"{arena_base}/events/{event['id']}", headers=auth
        )
        event_detail.raise_for_status()
        assert event_detail.json()["data"]["status"] == "ended"

        return {
            "room_id": room["id"],
            "pin": room["pin"],
            "host_events": host_events,
            "guest_events": guest_events,
            "score": results["standings"][0]["score"],
            "nickname": results["standings"][0]["nickname"],
            "rematch_room_id": new_room["id"],
            "rematch_pin": new_room["pin"],
            "event_id": event["id"],
            "event_pin": event_room["pin"],
            "event_xp": claim_data["xp_awarded"],
        }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--api", default="http://127.0.0.1:8000/api")
    parser.add_argument("--ws", default="ws://127.0.0.1:8001/ws/arena")
    args = parser.parse_args()
    print(json.dumps(asyncio.run(run_smoke(args.api, args.ws)), indent=2))


if __name__ == "__main__":
    main()
