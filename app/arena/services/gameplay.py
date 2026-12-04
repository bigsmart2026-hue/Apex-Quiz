"""Arena live question flow, answer locking, reveal, and scoring."""
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.arena.models import (
    ArenaAnswer,
    ArenaAnswerKey,
    ArenaParticipant,
    ArenaQuestion,
    ArenaRoom,
)
from app.arena.nicknames import get_naija_nickname
from app.arena.room_schemas import (
    ArenaAnswerSubmitRequest,
    ArenaRoomResponse,
)
from app.arena.services import rooms
from app.config.settings import get_settings


settings = get_settings()


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: Optional[datetime]) -> Optional[datetime]:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


async def _current_question(
    session: AsyncSession,
    room: ArenaRoom,
) -> tuple[ArenaQuestion, ArenaAnswerKey]:
    row = (
        await session.execute(
            select(ArenaQuestion, ArenaAnswerKey)
            .join(ArenaAnswerKey, ArenaAnswerKey.question_id == ArenaQuestion.id)
            .where(
                ArenaQuestion.version_id == room.version_id,
                ArenaQuestion.position == room.current_question_index + 1,
            )
        )
    ).first()
    if row is None:
        raise rooms._conflict("The current question is unavailable")
    question, answer_key = row
    return question, answer_key


def _score_for(
    *,
    started_at: datetime,
    ends_at: datetime,
    submitted_at: datetime,
    is_correct: bool,
) -> int:
    if not is_correct:
        return 0
    total_ms = max(1.0, (ends_at - started_at).total_seconds() * 1000)
    remaining_ms = max(
        0.0,
        min(total_ms, (ends_at - submitted_at).total_seconds() * 1000),
    )
    bonus = round(settings.ARENA_SPEED_BONUS_MAX * (remaining_ms / total_ms))
    return settings.ARENA_BASE_POINTS + bonus


async def _recount_scores(session: AsyncSession, room: ArenaRoom) -> None:
    totals = {
        participant_id: int(points or 0)
        for participant_id, points in (
            await session.execute(
                select(
                    ArenaAnswer.participant_id,
                    func.sum(ArenaAnswer.points),
                )
                .where(ArenaAnswer.room_id == room.id)
                .group_by(ArenaAnswer.participant_id)
            )
        ).all()
    }
    players = (
        await session.execute(
            select(ArenaParticipant).where(
                ArenaParticipant.room_id == room.id,
                ArenaParticipant.role == "player",
            )
        )
    ).scalars().all()
    for player in players:
        player.score = totals.get(player.id, 0)
        session.add(player)


async def _assign_nicknames(session: AsyncSession, room: ArenaRoom) -> None:
    by_participant: dict[uuid.UUID, list[ArenaAnswer]] = {}
    answers = (
        await session.execute(
            select(ArenaAnswer).where(ArenaAnswer.room_id == room.id)
        )
    ).scalars().all()
    for answer in answers:
        by_participant.setdefault(answer.participant_id, []).append(answer)

    players = (
        await session.execute(
            select(ArenaParticipant)
            .where(
                ArenaParticipant.room_id == room.id,
                ArenaParticipant.role == "player",
            )
            .order_by(ArenaParticipant.joined_at)
        )
    ).scalars().all()
    ordered = sorted(
        players,
        key=lambda player: (
            -sum(answer.points for answer in by_participant.get(player.id, [])),
            player.joined_at,
        ),
    )
    for rank, player in enumerate(ordered, start=1):
        player_answers = by_participant.get(player.id, [])
        answered_count = len(player_answers)
        correct_count = sum(1 for answer in player_answers if answer.is_correct)
        accuracy = (correct_count / answered_count * 100) if answered_count else 0
        avg_answer_sec = (
            sum(answer.time_ms for answer in player_answers)
            / answered_count
            / 1000
            if answered_count
            else 0
        )
        player.nickname = get_naija_nickname(
            accuracy_pct=accuracy,
            avg_answer_sec=avg_answer_sec,
            rank=rank,
            player_count=len(ordered),
        )
        session.add(player)


async def open_question(
    session: AsyncSession,
    room: ArenaRoom,
    *,
    index: Optional[int] = None,
) -> ArenaRoomResponse:
    target_index = room.current_question_index if index is None else index
    if target_index >= room.total_questions:
        return await finish_room(session, room)
    if target_index < 0:
        raise rooms._bad_request("Invalid question index")
    if room.status in {"ended", "cancelled"}:
        raise rooms._conflict("This room has ended")

    now = _utcnow()
    duration = rooms.effective_question_seconds(room)
    ends_at = now + timedelta(seconds=duration)
    room.status = "live"
    room.phase = "question"
    room.current_question_index = target_index
    room.question_started_at = now
    room.question_ends_at = ends_at
    room.question_revealed_at = None
    room.phase_ends_at = ends_at
    room.updated_at = now
    session.add(room)
    await session.flush()

    snapshot = await rooms.room_snapshot(session, room)
    rooms.add_room_event(
        session,
        room,
        "question.opened",
        snapshot,
        question_index=target_index,
    )
    await session.flush()
    return snapshot


async def submit_answer(
    session: AsyncSession,
    participant: ArenaParticipant,
    request: ArenaAnswerSubmitRequest,
) -> ArenaRoomResponse:
    if participant.role != "player":
        raise rooms._forbidden("Only players can answer questions")
    room = await rooms._get_room(session, participant.room_id)
    if room.status != "live" or room.phase != "question":
        raise rooms._conflict("Answers are not open right now")
    if await _already_answered(
        session,
        room,
        participant.id,
        room.current_question_index,
    ):
        raise rooms._conflict("You already answered this question")

    question, answer_key = await _current_question(session, room)
    option_ids = {
        str(option.get("id", "")).casefold(): str(option.get("id", ""))
        for option in (question.options or [])
    }
    selected = option_ids.get(request.selected_option_id.casefold())
    if not selected:
        raise rooms._bad_request("Select one of the available answer options")

    now = _utcnow()
    started_at = _as_utc(room.question_started_at) or now
    ends_at = _as_utc(room.question_ends_at) or now
    grace = timedelta(milliseconds=settings.ARENA_ANSWER_GRACE_MS)
    if now > ends_at + grace:
        raise rooms._conflict("Time is up for this question")

    is_correct = selected.casefold() == answer_key.correct_option_id.casefold()
    answer = ArenaAnswer(
        room_id=room.id,
        participant_id=participant.id,
        question_id=question.id,
        question_index=room.current_question_index,
        selected_option_id=selected,
        is_correct=is_correct,
        points=_score_for(
            started_at=started_at,
            ends_at=ends_at,
            submitted_at=now,
            is_correct=is_correct,
        ),
        time_ms=max(0, int((now - started_at).total_seconds() * 1000)),
        submitted_at=now,
    )
    session.add(answer)
    try:
        await session.flush()
    except IntegrityError:
        await session.rollback()
        raise rooms._conflict("You already answered this question")

    snapshot = await rooms.room_snapshot(session, room)
    rooms.add_room_event(
        session,
        room,
        "answer.received",
        snapshot,
        question_index=room.current_question_index,
        answered_count=snapshot.answered_count,
    )
    await session.flush()
    return await rooms.room_snapshot(session, room, viewer=participant)


async def _already_answered(
    session: AsyncSession,
    room: ArenaRoom,
    participant_id: uuid.UUID,
    question_index: int,
) -> bool:
    existing = (
        await session.execute(
            select(ArenaAnswer.id).where(
                ArenaAnswer.room_id == room.id,
                ArenaAnswer.participant_id == participant_id,
                ArenaAnswer.question_index == question_index,
            )
        )
    ).first()
    return existing is not None


async def reveal_question(
    session: AsyncSession,
    room: ArenaRoom,
) -> ArenaRoomResponse:
    if room.status == "ended":
        return await rooms.room_snapshot(session, room)
    if room.status != "live":
        raise rooms._conflict("Only a live room can reveal a question")
    if room.phase == "reveal":
        return await rooms.room_snapshot(session, room)
    if room.phase != "question":
        raise rooms._conflict("There is no open question to reveal")

    question, answer_key = await _current_question(session, room)
    config = rooms._normalized_settings(room)
    now = _utcnow()
    reveal_pause = max(0, int(config["reveal_pause_seconds"]))
    room.phase = "reveal"
    room.question_revealed_at = now
    room.phase_ends_at = now + timedelta(seconds=reveal_pause)
    room.updated_at = now
    session.add(room)
    await _recount_scores(session, room)
    await session.flush()

    snapshot = await rooms.room_snapshot(session, room)
    rooms.add_room_event(
        session,
        room,
        "question.revealed",
        snapshot,
        question_index=room.current_question_index,
        correct_option_id=answer_key.correct_option_id,
        answered_count=snapshot.answered_count,
    )
    await session.flush()
    return snapshot


async def advance_question(
    session: AsyncSession,
    room: ArenaRoom,
) -> ArenaRoomResponse:
    if room.status in {"ended", "cancelled"}:
        raise rooms._conflict("This room has ended")
    if room.status != "live":
        raise rooms._conflict("Resume the room before advancing")
    if room.phase != "reveal":
        raise rooms._conflict("Reveal the current question before advancing")
    next_index = room.current_question_index + 1
    if next_index >= room.total_questions:
        return await finish_room(session, room)
    return await open_question(session, room, index=next_index)


async def finish_room(
    session: AsyncSession,
    room: ArenaRoom,
    *,
    updated_by: Optional[ArenaParticipant] = None,
) -> ArenaRoomResponse:
    if room.status in {"ended", "cancelled"}:
        return await rooms.room_snapshot(session, room, viewer=updated_by)
    now = _utcnow()
    await _recount_scores(session, room)
    await _assign_nicknames(session, room)
    room.status = "ended"
    room.phase = "ended"
    room.ended_at = now
    room.phase_ends_at = None
    room.updated_at = now
    session.add(room)
    await session.flush()

    snapshot = await rooms.room_snapshot(session, room)
    rooms.add_room_event(session, room, "room.ended", snapshot)
    await session.flush()
    return await rooms.room_snapshot(session, room, viewer=updated_by)


async def auto_advance_if_due(
    session: AsyncSession,
    room_id: uuid.UUID,
) -> list[str]:
    room = (
        await session.execute(
            select(ArenaRoom)
            .where(ArenaRoom.id == room_id)
            .with_for_update(skip_locked=True)
        )
    ).scalars().first()
    if room is None or room.status != "live":
        return []

    now = _utcnow()
    events: list[str] = []
    if room.phase == "question":
        ends_at = _as_utc(room.question_ends_at)
        if ends_at is not None and now >= ends_at:
            await reveal_question(session, room)
            events.append("question.revealed")
    elif room.phase == "reveal":
        config = rooms._normalized_settings(room)
        ends_at = _as_utc(room.phase_ends_at)
        if config["auto_advance"] and ends_at is not None and now >= ends_at:
            if room.current_question_index + 1 >= room.total_questions:
                await finish_room(session, room)
                events.append("room.ended")
            else:
                await open_question(
                    session,
                    room,
                    index=room.current_question_index + 1,
                )
                events.append("question.opened")
    return events


__all__ = [
    "open_question",
    "submit_answer",
    "reveal_question",
    "advance_question",
    "finish_room",
    "auto_advance_if_due",
]
