"""Arena generation job creation and background processing."""
import logging
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.arena.models import ArenaGenerationJob
from app.arena.schemas import (
    ArenaJobResponse,
    ArenaQuizCreateRequest,
    ArenaQuestionInput,
)
from app.arena.services import content, generation, quota
from app.arena.services.quota import ArenaQuotaExceeded
from app.models.database import User
from app.models.session import async_session_maker
from app.schemas.common import ErrorCode, ErrorDetail


logger = logging.getLogger(__name__)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def job_response(job: ArenaGenerationJob) -> ArenaJobResponse:
    return ArenaJobResponse(
        id=job.id,
        type=job.type,
        status=job.status,
        progress=job.progress,
        result_quiz_id=job.result_quiz_id,
        error=job.error,
        attempts=job.attempts,
        max_attempts=job.max_attempts,
        created_at=job.created_at,
        updated_at=job.updated_at,
        started_at=job.started_at,
        completed_at=job.completed_at,
    )


async def get_job(
    session: AsyncSession, job_id: uuid.UUID, owner_id: uuid.UUID
) -> ArenaGenerationJob:
    result = await session.execute(
        select(ArenaGenerationJob).where(
            ArenaGenerationJob.id == job_id,
            ArenaGenerationJob.owner_id == owner_id,
        )
    )
    job = result.scalars().first()
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Arena generation job not found",
        )
    return job


async def create_generation_job(
    session: AsyncSession,
    *,
    owner: User,
    job_type: str,
    payload: dict,
    source_filename: Optional[str] = None,
    source_bytes: Optional[bytes] = None,
) -> ArenaGenerationJob:
    limit = content.generation_limit_for(owner)
    try:
        await quota.consume_generation(session, user_id=owner.id, limit=limit)
    except ArenaQuotaExceeded as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=ErrorDetail(
                code=ErrorCode.TIER_LIMIT_EXCEEDED,
                message=(
                    f"Monthly Arena AI generation limit reached "
                    f"({exc.used}/{exc.limit})."
                ),
                recoverable=True,
                suggestions=["Upgrade to premium for more generations"],
            ).model_dump(),
        ) from exc

    job = ArenaGenerationJob(
        owner_id=owner.id,
        type=job_type,
        status="queued",
        progress=0,
        payload=payload,
        source_filename=source_filename,
        source_bytes=source_bytes,
        run_at=_utcnow(),
    )
    session.add(job)
    content.add_audit_log(
        session,
        actor_user_id=owner.id,
        action="arena.generation.queued",
        target_type="arena_generation_job",
        target_id=str(job.id),
        details={"type": job_type},
    )
    await session.flush()
    return job


async def _claim_job() -> Optional[uuid.UUID]:
    async with async_session_maker() as session:
        result = await session.execute(
            select(ArenaGenerationJob)
            .where(
                ArenaGenerationJob.status == "queued",
                ArenaGenerationJob.run_at <= _utcnow(),
            )
            .order_by(ArenaGenerationJob.run_at, ArenaGenerationJob.created_at)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        job = result.scalars().first()
        if job is None:
            return None
        job.status = "running"
        job.progress = 5
        job.attempts = int(job.attempts or 0) + 1
        job.started_at = _utcnow()
        job.updated_at = _utcnow()
        session.add(job)
        await session.commit()
        return job.id


async def _job_context(
    job_id: uuid.UUID,
) -> Optional[tuple[ArenaGenerationJob, User]]:
    async with async_session_maker() as session:
        job = await session.get(ArenaGenerationJob, job_id)
        if job is None:
            return None
        owner = await session.get(User, job.owner_id)
        if owner is None:
            return None
        # Detach a copy of the values needed after the session closes.
        job_copy = ArenaGenerationJob(
            id=job.id,
            owner_id=job.owner_id,
            type=job.type,
            status=job.status,
            progress=job.progress,
            payload=dict(job.payload or {}),
            source_filename=job.source_filename,
            source_bytes=job.source_bytes,
            result_quiz_id=job.result_quiz_id,
            error=job.error,
            attempts=job.attempts,
            max_attempts=job.max_attempts,
            run_at=job.run_at,
            started_at=job.started_at,
            completed_at=job.completed_at,
            created_at=job.created_at,
            updated_at=job.updated_at,
        )
        owner_copy = User(
            id=owner.id,
            email=owner.email,
            hashed_password=owner.hashed_password,
            full_name=owner.full_name,
            tier=owner.tier,
            is_paid=owner.is_paid,
            is_active=owner.is_active,
        )
        return job_copy, owner_copy


def _title_for(job: ArenaGenerationJob, payload: dict) -> str:
    title = (
        payload.get("title")
        or payload.get("topic")
        or (Path(job.source_filename).stem if job.source_filename else "")
        or "Untitled Arena Quiz"
    )
    return str(title).strip()[:120] or "Untitled Arena Quiz"


async def _run_generation(
    job: ArenaGenerationJob, owner: User
) -> list[ArenaQuestionInput]:
    payload = job.payload or {}
    difficulty = payload.get("difficulty", "medium")
    question_types = payload.get("question_types") or ["mcq"]
    question_count = int(payload.get("question_count") or 20)
    tier = "premium" if owner.is_paid else "free"

    if job.type == "pdf":
        if not job.source_bytes or not job.source_filename:
            raise generation.ArenaGenerationError("The uploaded PDF is missing")
        return await generation.generate_from_pdf(
            file_bytes=job.source_bytes,
            filename=job.source_filename,
            question_count=question_count,
            difficulty=difficulty,
            question_types=question_types,
            tier=tier,
        )

    topic = str(payload.get("topic") or "").strip()
    if not topic:
        raise generation.ArenaGenerationError("A topic is required")
    return await generation.generate_from_topic(
        topic=topic,
        subject=payload.get("subject"),
        question_count=question_count,
        difficulty=difficulty,
        question_types=question_types,
    )


async def _persist_success(
    job_id: uuid.UUID,
    owner_id: uuid.UUID,
    questions: list[ArenaQuestionInput],
    payload: dict,
) -> None:
    async with async_session_maker() as session:
        job = await session.get(ArenaGenerationJob, job_id)
        owner = await session.get(User, owner_id)
        if job is None or owner is None:
            return
        if job.status != "running":
            return

        try:
            request = ArenaQuizCreateRequest(
                title=_title_for(job, payload),
                subject=payload.get("subject"),
                topic=payload.get("topic"),
                difficulty=payload.get("difficulty"),
                source_type="pdf" if job.type == "pdf" else "topic",
                source_ref=job.source_filename,
                questions=questions,
            )
            quiz = await content.create_quiz(session, owner, request)
            if payload.get("auto_publish"):
                await content.publish_quiz(session, owner, quiz.id)

            job.status = "succeeded"
            job.progress = 100
            job.result_quiz_id = quiz.id
            job.completed_at = _utcnow()
            job.updated_at = _utcnow()
            job.source_bytes = None
            job.error = None
            session.add(job)
            await quota.record_generated_questions(
                session, user_id=owner.id, count=len(questions)
            )
            content.add_audit_log(
                session,
                actor_user_id=owner.id,
                action="arena.generation.succeeded",
                target_type="arena_generation_job",
                target_id=str(job.id),
                details={"quiz_id": str(quiz.id), "question_count": len(questions)},
            )
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def _persist_failure(job_id: uuid.UUID, error: str) -> None:
    async with async_session_maker() as session:
        job = await session.get(ArenaGenerationJob, job_id)
        if job is None:
            return

        job.error = error[:4000]
        job.updated_at = _utcnow()
        if job.attempts < job.max_attempts:
            delay_seconds = 30 * (2 ** max(0, job.attempts - 1))
            job.status = "queued"
            job.progress = 0
            job.run_at = _utcnow() + timedelta(seconds=delay_seconds)
        else:
            job.status = "failed"
            job.completed_at = _utcnow()
            job.source_bytes = None
            await quota.refund_generation(session, user_id=job.owner_id)

        session.add(job)
        content.add_audit_log(
            session,
            actor_user_id=job.owner_id,
            action="arena.generation.failed",
            target_type="arena_generation_job",
            target_id=str(job.id),
            details={"status": job.status, "error": job.error[:500]},
        )
        await session.commit()


async def process_next_job() -> bool:
    """Claim and process one queued job. Returns False when the queue is empty."""
    job_id = await _claim_job()
    if job_id is None:
        return False

    context = await _job_context(job_id)
    if context is None:
        await _persist_failure(job_id, "The job owner no longer exists")
        return True

    job, owner = context
    try:
        questions = await _run_generation(job, owner)
        await _persist_success(job_id, owner.id, questions, job.payload or {})
    except Exception as exc:
        logger.exception("Arena generation job %s failed", job_id)
        await _persist_failure(job_id, str(exc))
    return True


async def run_once() -> int:
    processed = 0
    while await process_next_job():
        processed += 1
    return processed


def serialize_job(job: ArenaGenerationJob) -> ArenaJobResponse:
    return job_response(job)
