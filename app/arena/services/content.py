"""Arena quiz content lifecycle.

Drafts are editable, published versions are immutable. Editing a published
quiz creates a new draft copy of the current version; publishing supersedes
the previous current version.
"""
import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Iterable, Optional

from fastapi import HTTPException, status
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.arena.models import (
    ArenaAnswerKey,
    ArenaAuditLog,
    ArenaQuestion,
    ArenaQuiz,
    ArenaQuizVersion,
    ArenaUsage,
)
from app.arena.schemas import (
    ArenaDraftResponse,
    ArenaOption,
    ArenaPublishResponse,
    ArenaQuestionInput,
    ArenaQuestionResponse,
    ArenaQuizCreateRequest,
    ArenaQuizDetail,
    ArenaQuizListResponse,
    ArenaQuizSummary,
    ArenaQuizUpdateRequest,
    ArenaVersionResponse,
    ArenaVersionSummary,
)
from app.config.settings import get_settings
from app.models.database import User


settings = get_settings()


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _not_found(message: str = "Arena quiz not found") -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=message)


def _conflict(message: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=message)


def question_limit_for(user: User) -> int:
    return (
        settings.ARENA_MAX_QUESTIONS_PREMIUM
        if user.is_paid
        else settings.ARENA_MAX_QUESTIONS_FREE
    )


def generation_limit_for(user: User) -> int:
    return (
        settings.ARENA_AI_GENERATIONS_PREMIUM_MONTHLY
        if user.is_paid
        else settings.ARENA_AI_GENERATIONS_FREE_MONTHLY
    )


def add_audit_log(
    session: AsyncSession,
    *,
    actor_user_id: Optional[uuid.UUID],
    action: str,
    target_type: str,
    target_id: Optional[str],
    details: Optional[dict] = None,
) -> None:
    session.add(
        ArenaAuditLog(
            actor_user_id=actor_user_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            details=details or {},
        )
    )


def _content_hash(questions: Iterable[ArenaQuestionInput]) -> str:
    payload = [
        {
            "type": question.type,
            "prompt": question.prompt,
            "options": [option.model_dump() for option in question.options],
            "correct_option_id": question.correct_option_id,
            "difficulty": question.difficulty,
            "topic_tags": question.topic_tags,
            "explanation": question.explanation,
            "source_reference": question.source_reference,
        }
        for question in questions
    ]
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


async def _next_version_number(session: AsyncSession, quiz_id: uuid.UUID) -> int:
    result = await session.execute(
        select(func.max(ArenaQuizVersion.version_number)).where(
            ArenaQuizVersion.quiz_id == quiz_id
        )
    )
    return int(result.scalar_one_or_none() or 0) + 1


async def _load_questions(
    session: AsyncSession, version_id: uuid.UUID
) -> list[tuple[ArenaQuestion, ArenaAnswerKey]]:
    result = await session.execute(
        select(ArenaQuestion, ArenaAnswerKey)
        .join(ArenaAnswerKey, ArenaAnswerKey.question_id == ArenaQuestion.id)
        .where(ArenaQuestion.version_id == version_id)
        .order_by(ArenaQuestion.position)
    )
    return list(result.all())


def _serialize_question(
    question: ArenaQuestion, answer: ArenaAnswerKey
) -> ArenaQuestionResponse:
    return ArenaQuestionResponse(
        id=question.id,
        position=question.position,
        type=question.type,
        prompt=question.prompt,
        options=[ArenaOption.model_validate(option) for option in question.options],
        correct_option_id=answer.correct_option_id,
        difficulty=question.difficulty,
        topic_tags=list(question.topic_tags or []),
        explanation=question.explanation,
        source_reference=question.source_reference,
    )


def _version_summary(version: Optional[ArenaQuizVersion]) -> Optional[ArenaVersionSummary]:
    if version is None:
        return None
    return ArenaVersionSummary(
        id=version.id,
        version_number=version.version_number,
        status=version.status,
        question_count=version.question_count,
        created_at=version.created_at,
        published_at=version.published_at,
    )


def _summary(
    quiz: ArenaQuiz,
    draft: Optional[ArenaQuizVersion],
    current: Optional[ArenaQuizVersion],
) -> ArenaQuizSummary:
    return ArenaQuizSummary(
        id=quiz.id,
        title=quiz.title,
        subject=quiz.subject,
        topic=quiz.topic,
        difficulty=quiz.difficulty,
        status=quiz.status,
        source_type=quiz.source_type,
        draft_version_id=quiz.draft_version_id,
        current_version_id=quiz.current_version_id,
        draft_question_count=draft.question_count if draft else 0,
        published_question_count=current.question_count if current else 0,
        current_version_number=current.version_number if current else None,
        created_at=quiz.created_at,
        updated_at=quiz.updated_at,
    )


async def _versions_for(
    session: AsyncSession, quizzes: list[ArenaQuiz]
) -> dict[uuid.UUID, ArenaQuizVersion]:
    version_ids = {
        version_id
        for quiz in quizzes
        for version_id in (quiz.draft_version_id, quiz.current_version_id)
        if version_id is not None
    }
    if not version_ids:
        return {}
    result = await session.execute(
        select(ArenaQuizVersion).where(ArenaQuizVersion.id.in_(version_ids))
    )
    return {version.id: version for version in result.scalars().all()}


async def get_owned_quiz(
    session: AsyncSession, quiz_id: uuid.UUID, owner_id: uuid.UUID
) -> ArenaQuiz:
    result = await session.execute(
        select(ArenaQuiz).where(ArenaQuiz.id == quiz_id, ArenaQuiz.owner_id == owner_id)
    )
    quiz = result.scalars().first()
    if quiz is None:
        raise _not_found()
    return quiz


async def _get_version(
    session: AsyncSession, version_id: uuid.UUID
) -> Optional[ArenaQuizVersion]:
    result = await session.execute(
        select(ArenaQuizVersion).where(ArenaQuizVersion.id == version_id)
    )
    return result.scalars().first()


async def list_quizzes(
    session: AsyncSession,
    owner_id: uuid.UUID,
    *,
    limit: int,
    offset: int,
    status_filter: Optional[str] = None,
) -> ArenaQuizListResponse:
    filters = [ArenaQuiz.owner_id == owner_id]
    if status_filter:
        filters.append(ArenaQuiz.status == status_filter)

    total_result = await session.execute(
        select(func.count()).select_from(ArenaQuiz).where(*filters)
    )
    total = int(total_result.scalar_one() or 0)

    result = await session.execute(
        select(ArenaQuiz)
        .where(*filters)
        .order_by(ArenaQuiz.updated_at.desc())
        .limit(limit)
        .offset(offset)
    )
    quizzes = list(result.scalars().all())
    versions = await _versions_for(session, quizzes)

    items = []
    for quiz in quizzes:
        draft = versions.get(quiz.draft_version_id) if quiz.draft_version_id else None
        current = versions.get(quiz.current_version_id) if quiz.current_version_id else None
        items.append(_summary(quiz, draft, current))

    return ArenaQuizListResponse(items=items, total=total, limit=limit, offset=offset)


async def get_quiz_detail(
    session: AsyncSession, quiz_id: uuid.UUID, owner_id: uuid.UUID
) -> ArenaQuizDetail:
    quiz = await get_owned_quiz(session, quiz_id, owner_id)
    draft = await _get_version(session, quiz.draft_version_id) if quiz.draft_version_id else None
    current = (
        await _get_version(session, quiz.current_version_id)
        if quiz.current_version_id
        else None
    )
    summary = _summary(quiz, draft, current)
    return ArenaQuizDetail(
        **summary.model_dump(),
        draft=_version_summary(draft),
        current=_version_summary(current),
    )


async def _insert_questions(
    session: AsyncSession,
    version_id: uuid.UUID,
    questions: list[ArenaQuestionInput],
) -> None:
    for position, item in enumerate(questions, start=1):
        question = ArenaQuestion(
            version_id=version_id,
            position=position,
            type=item.type,
            prompt=item.prompt,
            options=[option.model_dump() for option in item.options],
            difficulty=item.difficulty,
            topic_tags=list(item.topic_tags),
            explanation=item.explanation,
            source_reference=item.source_reference,
        )
        session.add(question)
        session.add(
            ArenaAnswerKey(
                question_id=question.id,
                correct_option_id=item.correct_option_id,
            )
        )


async def _delete_questions(session: AsyncSession, version_id: uuid.UUID) -> None:
    question_ids = select(ArenaQuestion.id).where(ArenaQuestion.version_id == version_id)
    await session.execute(
        delete(ArenaAnswerKey).where(ArenaAnswerKey.question_id.in_(question_ids))
    )
    await session.execute(delete(ArenaQuestion).where(ArenaQuestion.version_id == version_id))


async def _create_version(
    session: AsyncSession,
    *,
    quiz: ArenaQuiz,
    actor_id: uuid.UUID,
    questions: list[ArenaQuestionInput],
    status_value: str = "draft",
) -> ArenaQuizVersion:
    version = ArenaQuizVersion(
        quiz_id=quiz.id,
        version_number=await _next_version_number(session, quiz.id),
        status=status_value,
        question_count=len(questions),
        created_by=actor_id,
    )
    session.add(version)
    await session.flush()
    await _insert_questions(session, version.id, questions)
    return version


async def _copy_questions(
    session: AsyncSession, version_id: uuid.UUID
) -> list[ArenaQuestionInput]:
    rows = await _load_questions(session, version_id)
    copies: list[ArenaQuestionInput] = []
    for question, answer in rows:
        copies.append(
            ArenaQuestionInput(
                type=question.type,
                prompt=question.prompt,
                options=[ArenaOption.model_validate(option) for option in question.options],
                correct_option_id=answer.correct_option_id,
                difficulty=question.difficulty,
                topic_tags=list(question.topic_tags or []),
                explanation=question.explanation,
                source_reference=question.source_reference,
            )
        )
    return copies


async def create_quiz(
    session: AsyncSession,
    owner: User,
    request: ArenaQuizCreateRequest,
) -> ArenaQuizDetail:
    limit = question_limit_for(owner)
    if len(request.questions) > limit:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Your plan allows at most {limit} questions per Arena quiz",
        )

    quiz = ArenaQuiz(
        owner_id=owner.id,
        title=request.title,
        subject=request.subject,
        topic=request.topic,
        difficulty=request.difficulty,
        source_type=request.source_type,
        source_ref=request.source_ref,
        status="draft",
    )
    session.add(quiz)
    await session.flush()

    version = await _create_version(
        session,
        quiz=quiz,
        actor_id=owner.id,
        questions=request.questions,
    )
    quiz.draft_version_id = version.id
    quiz.updated_at = _utcnow()
    session.add(quiz)
    add_audit_log(
        session,
        actor_user_id=owner.id,
        action="arena.quiz.created",
        target_type="arena_quiz",
        target_id=str(quiz.id),
        details={"title": quiz.title, "question_count": len(request.questions)},
    )
    await session.flush()
    return await get_quiz_detail(session, quiz.id, owner.id)


async def _ensure_draft(
    session: AsyncSession, quiz: ArenaQuiz, actor_id: uuid.UUID
) -> ArenaQuizVersion:
    if quiz.draft_version_id:
        version = await _get_version(session, quiz.draft_version_id)
        if version is not None:
            return version

    base_questions: list[ArenaQuestionInput] = []
    if quiz.current_version_id:
        base_questions = await _copy_questions(session, quiz.current_version_id)

    version = await _create_version(
        session,
        quiz=quiz,
        actor_id=actor_id,
        questions=base_questions,
    )
    quiz.draft_version_id = version.id
    session.add(quiz)
    await session.flush()
    return version


async def update_quiz(
    session: AsyncSession,
    owner: User,
    quiz_id: uuid.UUID,
    request: ArenaQuizUpdateRequest,
) -> ArenaQuizDetail:
    quiz = await get_owned_quiz(session, quiz_id, owner.id)
    if quiz.status == "archived":
        raise _conflict("Archived quizzes cannot be edited")

    fields_set = request.model_fields_set
    if "title" in fields_set and request.title is not None:
        quiz.title = request.title
    if "subject" in fields_set:
        quiz.subject = request.subject
    if "topic" in fields_set:
        quiz.topic = request.topic
    if "difficulty" in fields_set:
        quiz.difficulty = request.difficulty

    if "questions" in fields_set and request.questions is not None:
        limit = question_limit_for(owner)
        if len(request.questions) > limit:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Your plan allows at most {limit} questions per Arena quiz",
            )
        version = await _ensure_draft(session, quiz, owner.id)
        await _delete_questions(session, version.id)
        await _insert_questions(session, version.id, request.questions)
        version.question_count = len(request.questions)
        session.add(version)

    quiz.updated_at = _utcnow()
    session.add(quiz)
    add_audit_log(
        session,
        actor_user_id=owner.id,
        action="arena.quiz.updated",
        target_type="arena_quiz",
        target_id=str(quiz.id),
        details={"fields": sorted(fields_set)},
    )
    await session.flush()
    return await get_quiz_detail(session, quiz.id, owner.id)


async def get_draft(
    session: AsyncSession, quiz_id: uuid.UUID, owner_id: uuid.UUID
) -> ArenaDraftResponse:
    quiz = await get_owned_quiz(session, quiz_id, owner_id)
    if not quiz.draft_version_id:
        raise _not_found("This quiz has no draft version")
    version = await _get_version(session, quiz.draft_version_id)
    if version is None:
        raise _not_found("This quiz has no draft version")
    rows = await _load_questions(session, version.id)
    return ArenaDraftResponse(
        quiz_id=quiz.id,
        version_id=version.id,
        version_number=version.version_number,
        status=version.status,
        questions=[_serialize_question(question, answer) for question, answer in rows],
    )


async def publish_quiz(
    session: AsyncSession, owner: User, quiz_id: uuid.UUID
) -> ArenaPublishResponse:
    quiz = await get_owned_quiz(session, quiz_id, owner.id)
    if not quiz.draft_version_id:
        raise _conflict("This quiz has no draft to publish")
    draft = await _get_version(session, quiz.draft_version_id)
    if draft is None:
        raise _conflict("This quiz has no draft to publish")

    rows = await _load_questions(session, draft.id)
    if not rows:
        raise _conflict("Add at least one question before publishing")

    questions = [
        ArenaQuestionInput(
            type=question.type,
            prompt=question.prompt,
            options=[ArenaOption.model_validate(option) for option in question.options],
            correct_option_id=answer.correct_option_id,
            difficulty=question.difficulty,
            topic_tags=list(question.topic_tags or []),
            explanation=question.explanation,
            source_reference=question.source_reference,
        )
        for question, answer in rows
    ]
    draft.content_hash = _content_hash(questions)
    draft.question_count = len(rows)
    draft.status = "published"
    draft.published_at = _utcnow()

    if quiz.current_version_id and quiz.current_version_id != draft.id:
        previous = await _get_version(session, quiz.current_version_id)
        if previous is not None:
            previous.status = "superseded"
            session.add(previous)

    quiz.current_version_id = draft.id
    quiz.draft_version_id = None
    quiz.status = "published"
    quiz.updated_at = _utcnow()
    session.add_all([draft, quiz])
    add_audit_log(
        session,
        actor_user_id=owner.id,
        action="arena.quiz.published",
        target_type="arena_quiz",
        target_id=str(quiz.id),
        details={"version_id": str(draft.id), "question_count": len(rows)},
    )
    await session.flush()
    return ArenaPublishResponse(
        quiz_id=quiz.id,
        version_id=draft.id,
        version_number=draft.version_number,
        question_count=len(rows),
        status=draft.status,
    )


async def duplicate_quiz(
    session: AsyncSession, owner: User, quiz_id: uuid.UUID
) -> ArenaQuizDetail:
    source = await get_owned_quiz(session, quiz_id, owner.id)
    source_version_id = source.draft_version_id or source.current_version_id
    questions = (
        await _copy_questions(session, source_version_id)
        if source_version_id
        else []
    )

    clone = ArenaQuiz(
        owner_id=owner.id,
        title=f"Copy of {source.title}"[:120],
        subject=source.subject,
        topic=source.topic,
        difficulty=source.difficulty,
        source_type=source.source_type,
        source_ref=source.source_ref,
        status="draft",
    )
    session.add(clone)
    await session.flush()
    version = await _create_version(
        session,
        quiz=clone,
        actor_id=owner.id,
        questions=questions,
    )
    clone.draft_version_id = version.id
    session.add(clone)
    add_audit_log(
        session,
        actor_user_id=owner.id,
        action="arena.quiz.duplicated",
        target_type="arena_quiz",
        target_id=str(clone.id),
        details={"source_quiz_id": str(source.id)},
    )
    await session.flush()
    return await get_quiz_detail(session, clone.id, owner.id)


async def delete_quiz(
    session: AsyncSession, owner: User, quiz_id: uuid.UUID
) -> str:
    quiz = await get_owned_quiz(session, quiz_id, owner.id)
    if quiz.current_version_id:
        quiz.status = "archived"
        quiz.updated_at = _utcnow()
        session.add(quiz)
        result_status = "archived"
    else:
        if quiz.draft_version_id:
            await _delete_questions(session, quiz.draft_version_id)
            version = await _get_version(session, quiz.draft_version_id)
            if version is not None:
                await session.delete(version)
        await session.delete(quiz)
        result_status = "deleted"

    add_audit_log(
        session,
        actor_user_id=owner.id,
        action="arena.quiz.archived" if result_status == "archived" else "arena.quiz.deleted",
        target_type="arena_quiz",
        target_id=str(quiz.id),
        details={},
    )
    await session.flush()
    return result_status


async def get_version(
    session: AsyncSession,
    quiz_id: uuid.UUID,
    version_id: uuid.UUID,
    owner_id: uuid.UUID,
) -> ArenaVersionResponse:
    quiz = await get_owned_quiz(session, quiz_id, owner_id)
    version = await _get_version(session, version_id)
    if version is None or version.quiz_id != quiz.id:
        raise _not_found("Arena quiz version not found")
    rows = await _load_questions(session, version.id)
    return ArenaVersionResponse(
        quiz_id=quiz.id,
        version_id=version.id,
        version_number=version.version_number,
        status=version.status,
        question_count=version.question_count,
        created_at=version.created_at,
        published_at=version.published_at,
        questions=[_serialize_question(question, answer) for question, answer in rows],
    )


async def usage_for(session: AsyncSession, user_id: uuid.UUID) -> Optional[ArenaUsage]:
    period = _utcnow().strftime("%Y-%m")
    result = await session.execute(
        select(ArenaUsage).where(
            ArenaUsage.user_id == user_id, ArenaUsage.period == period
        )
    )
    return result.scalars().first()
