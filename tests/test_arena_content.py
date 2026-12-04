"""Arena content lifecycle and generation queue tests."""
import uuid
from datetime import datetime, timezone
from typing import Optional

import pytest
from sqlalchemy import delete
from sqlmodel import select

from app.arena.models import ArenaGenerationJob, ArenaQuiz, ArenaQuizVersion, ArenaUsage
from app.arena.schemas import ArenaQuestionInput
from app.arena.services import jobs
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


async def _new_user(
    db_session, *, email: Optional[str] = None, is_paid: bool = False
) -> User:
    user = User(
        email=email or f"{uuid.uuid4()}@example.com",
        hashed_password=hash_password("testpassword123"),
        full_name="Arena Test User",
        tier=SubscriptionTier.PREMIUM if is_paid else SubscriptionTier.FREE,
        is_paid=is_paid,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest.fixture(autouse=True)
def enable_arena(monkeypatch):
    monkeypatch.setattr(get_settings(), "ARENA_ENABLED", True)


@pytest.mark.asyncio
async def test_create_draft_publish_and_version(client, auth_headers, db_session):
    response = await client.post(
        "/api/arena/v1/quizzes",
        headers=auth_headers,
        json={
            "title": "Math Sprint",
            "subject": "Math",
            "difficulty": "easy",
            "questions": [_question()],
        },
    )
    assert response.status_code == 201
    quiz = response.json()["data"]
    quiz_id = quiz["id"]
    assert quiz["status"] == "draft"
    assert quiz["draft_question_count"] == 1
    assert quiz["current_version_id"] is None

    draft_response = await client.get(
        f"/api/arena/v1/quizzes/{quiz_id}/draft", headers=auth_headers
    )
    assert draft_response.status_code == 200
    draft = draft_response.json()["data"]
    assert draft["questions"][0]["correct_option_id"] == "b"

    publish_response = await client.post(
        f"/api/arena/v1/quizzes/{quiz_id}/publish", headers=auth_headers
    )
    assert publish_response.status_code == 200
    published = publish_response.json()["data"]
    assert published["status"] == "published"
    assert published["version_number"] == 1

    detail_response = await client.get(
        f"/api/arena/v1/quizzes/{quiz_id}", headers=auth_headers
    )
    detail = detail_response.json()["data"]
    assert detail["status"] == "published"
    assert detail["draft_version_id"] is None
    assert detail["current_version_number"] == 1

    update_response = await client.patch(
        f"/api/arena/v1/quizzes/{quiz_id}",
        headers=auth_headers,
        json={"questions": [_question("What is three plus three?", "b")]},
    )
    assert update_response.status_code == 200
    updated = update_response.json()["data"]
    assert updated["draft_version_id"] is not None
    assert updated["current_version_number"] == 1
    assert updated["draft_question_count"] == 1

    second_publish = await client.post(
        f"/api/arena/v1/quizzes/{quiz_id}/publish", headers=auth_headers
    )
    assert second_publish.status_code == 200
    assert second_publish.json()["data"]["version_number"] == 2

    old_version_id = published["version_id"]
    old_version_response = await client.get(
        f"/api/arena/v1/quizzes/{quiz_id}/versions/{old_version_id}",
        headers=auth_headers,
    )
    assert old_version_response.status_code == 200
    assert old_version_response.json()["data"]["status"] == "superseded"


@pytest.mark.asyncio
async def test_publish_rejects_empty_draft(client, auth_headers):
    response = await client.post(
        "/api/arena/v1/quizzes",
        headers=auth_headers,
        json={"title": "Empty", "questions": []},
    )
    quiz_id = response.json()["data"]["id"]

    publish_response = await client.post(
        f"/api/arena/v1/quizzes/{quiz_id}/publish", headers=auth_headers
    )
    assert publish_response.status_code == 409


@pytest.mark.asyncio
async def test_owner_isolation(client, auth_headers, db_session):
    response = await client.post(
        "/api/arena/v1/quizzes",
        headers=auth_headers,
        json={"title": "Private", "questions": [_question()]},
    )
    quiz_id = response.json()["data"]["id"]

    stranger = await _new_user(db_session)
    stranger_headers = _headers(stranger)

    for path in (
        f"/api/arena/v1/quizzes/{quiz_id}",
        f"/api/arena/v1/quizzes/{quiz_id}/draft",
    ):
        forbidden = await client.get(path, headers=stranger_headers)
        assert forbidden.status_code == 404

    update = await client.patch(
        f"/api/arena/v1/quizzes/{quiz_id}",
        headers=stranger_headers,
        json={"title": "Stolen"},
    )
    assert update.status_code == 404


@pytest.mark.asyncio
async def test_generation_quota_is_enforced(
    client, auth_headers, test_user, db_session, monkeypatch
):
    await db_session.execute(
        delete(ArenaUsage).where(ArenaUsage.user_id == test_user.id)
    )
    await db_session.commit()
    monkeypatch.setattr(get_settings(), "ARENA_AI_GENERATIONS_FREE_MONTHLY", 2)

    body = {
        "topic": "Photosynthesis",
        "question_count": 5,
        "difficulty": "medium",
        "question_types": ["mcq"],
    }
    first = await client.post(
        "/api/arena/v1/quizzes/generate/topic", headers=auth_headers, json=body
    )
    second = await client.post(
        "/api/arena/v1/quizzes/generate/topic", headers=auth_headers, json=body
    )
    third = await client.post(
        "/api/arena/v1/quizzes/generate/topic", headers=auth_headers, json=body
    )

    assert first.status_code == 202
    assert second.status_code == 202
    assert third.status_code == 403
    assert third.json()["detail"]["code"] == "TIER_LIMIT_EXCEEDED"


@pytest.mark.asyncio
async def test_worker_processes_job_into_a_quiz(
    db_session, test_user, monkeypatch
):
    from tests.conftest import test_session_maker

    monkeypatch.setattr(jobs, "async_session_maker", test_session_maker)
    await db_session.execute(delete(ArenaGenerationJob))
    await db_session.commit()

    job = ArenaGenerationJob(
        owner_id=test_user.id,
        type="topic",
        status="queued",
        progress=0,
        payload={
            "title": "Worker Quiz",
            "topic": "Photosynthesis",
            "question_count": 1,
            "difficulty": "easy",
            "question_types": ["mcq"],
            "auto_publish": False,
        },
        run_at=datetime.now(timezone.utc),
    )
    db_session.add(job)
    await db_session.commit()
    await db_session.refresh(job)

    async def fake_generation(_job, _owner):
        return [
            ArenaQuestionInput(
                type="mcq",
                prompt="What gas do plants release?",
                options=[
                    {"id": "a", "text": "Oxygen"},
                    {"id": "b", "text": "Nitrogen"},
                ],
                correct_option_id="a",
                difficulty="easy",
                topic_tags=["biology"],
                explanation="Plants release oxygen during photosynthesis.",
            )
        ]

    monkeypatch.setattr(jobs, "_run_generation", fake_generation)

    processed = await jobs.process_next_job()
    assert processed is True

    job_id = job.id
    db_session.expire_all()
    refreshed = await db_session.get(ArenaGenerationJob, job_id)
    assert refreshed.status == "succeeded", refreshed.error
    assert refreshed.result_quiz_id is not None
    assert refreshed.progress == 100

    quiz = await db_session.get(ArenaQuiz, refreshed.result_quiz_id)
    assert quiz is not None
    assert quiz.title == "Worker Quiz"
    assert quiz.draft_version_id is not None

    versions = await db_session.execute(
        select(ArenaQuizVersion).where(ArenaQuizVersion.quiz_id == quiz.id)
    )
    assert len(versions.scalars().all()) == 1
