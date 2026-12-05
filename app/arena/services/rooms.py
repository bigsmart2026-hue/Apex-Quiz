"""Arena room, lobby, and presence lifecycle services."""
import math
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.arena.models import (
    ArenaAnswer,
    ArenaAnswerKey,
    ArenaEvent,
    ArenaParticipant,
    ArenaQuestion,
    ArenaQuiz,
    ArenaQuizVersion,
    ArenaRoom,
)
from app.arena.room_schemas import (
    ArenaAnswerState,
    ArenaGameplayOption,
    ArenaGameplayQuestion,
    ArenaGameplayReveal,
    ArenaParticipantResponse,
    ArenaRoomCreateRequest,
    ArenaRoomEventInfo,
    ArenaRoomHostResponse,
    ArenaRoomJoinRequest,
    ArenaRoomListResponse,
    ArenaRoomResponse,
    ArenaRoomSettingsResponse,
    ArenaRoomSettingsUpdateRequest,
    ArenaRoomSummary,
    ArenaRoomTicketResponse,
)
from app.arena.services.tokens import create_ws_ticket
from app.config.settings import get_settings
from app.models.database import User
from app.schemas.common import ErrorCode, ErrorDetail


settings = get_settings()

ACTIVE_ROOM_STATUSES = ("lobby", "live", "paused")
PRESENT_PARTICIPANT_STATUSES = ("connected", "disconnected")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: Optional[datetime]) -> Optional[datetime]:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def effective_question_seconds(room: ArenaRoom) -> int:
    config = _normalized_settings(room)
    base = int(config["question_timer_seconds"])
    multiplier = int(config["time_multiplier_pct"])
    return max(5, math.ceil(base * (1 + multiplier / 100)))


def _gameplay_question(
    room: ArenaRoom,
    question: ArenaQuestion,
) -> ArenaGameplayQuestion:
    started_at = _as_utc(room.question_started_at) or _utcnow()
    ends_at = _as_utc(room.question_ends_at) or (
        started_at + timedelta(seconds=effective_question_seconds(room))
    )
    return ArenaGameplayQuestion(
        id=question.id,
        index=room.current_question_index,
        number=room.current_question_index + 1,
        total=room.total_questions,
        type=question.type,
        prompt=question.prompt,
        options=[
            ArenaGameplayOption(id=option["id"], text=option["text"])
            for option in (question.options or [])
        ],
        started_at=started_at,
        ends_at=ends_at,
    )


def _gameplay_reveal(
    room: ArenaRoom,
    question: ArenaQuestion,
    answer_key: ArenaAnswerKey,
) -> ArenaGameplayReveal:
    options = {option["id"]: option["text"] for option in (question.options or [])}
    return ArenaGameplayReveal(
        correct_option_id=answer_key.correct_option_id,
        correct_option_text=options.get(answer_key.correct_option_id),
        explanation=question.explanation,
        revealed_at=_as_utc(room.question_revealed_at) or _utcnow(),
        next_at=_as_utc(room.phase_ends_at),
    )


def _not_found(message: str = "Arena room not found") -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=message)


def _conflict(message: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=message)


def _forbidden(message: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=message)


def _bad_request(message: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=message)


def room_limit_for(user: User) -> int:
    """Return the number of simultaneously active rooms a host may own."""
    return (
        settings.ARENA_MAX_ROOMS_PREMIUM
        if user.is_paid
        else settings.ARENA_MAX_ROOMS_FREE
    )


def max_players_for(user: User) -> int:
    return (
        settings.ARENA_MAX_PLAYERS_PREMIUM
        if user.is_paid
        else settings.ARENA_MAX_PLAYERS_FREE
    )


def _default_settings(user: User) -> dict:
    return {
        "question_timer_seconds": settings.ARENA_DEFAULT_QUESTION_TIMER_SECONDS,
        "auto_advance": False,
        "reveal_pause_seconds": 3,
        "allow_late_join": True,
        "late_join_cutoff_pct": settings.ARENA_DEFAULT_LATE_JOIN_CUTOFF_PCT,
        "time_multiplier_pct": 0,
        "max_players": max_players_for(user),
        "max_spectators": settings.ARENA_MAX_SPECTATORS,
    }


def _normalized_settings(room: ArenaRoom) -> dict:
    defaults = {
        "question_timer_seconds": settings.ARENA_DEFAULT_QUESTION_TIMER_SECONDS,
        "auto_advance": False,
        "reveal_pause_seconds": 3,
        "allow_late_join": True,
        "late_join_cutoff_pct": settings.ARENA_DEFAULT_LATE_JOIN_CUTOFF_PCT,
        "time_multiplier_pct": 0,
        "max_players": settings.ARENA_MAX_PLAYERS_FREE,
        "max_spectators": settings.ARENA_MAX_SPECTATORS,
    }
    merged = {**defaults, **(room.settings or {})}
    if merged.get("time_multiplier_pct") not in (0, 25, 50):
        merged["time_multiplier_pct"] = 0
    return merged


def _settings_response(room: ArenaRoom) -> ArenaRoomSettingsResponse:
    return ArenaRoomSettingsResponse(**_normalized_settings(room))


async def _generate_pin(session: AsyncSession) -> str:
    length = max(4, min(int(settings.ARENA_PIN_LENGTH), 12))
    for _ in range(25):
        pin = f"{secrets.randbelow(10 ** length):0{length}d}"
        result = await session.execute(select(ArenaRoom.id).where(ArenaRoom.pin == pin))
        if result.first() is None:
            return pin
    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="Unable to allocate a room PIN right now",
    )


async def _get_room(session: AsyncSession, room_id: uuid.UUID) -> ArenaRoom:
    room = await session.get(ArenaRoom, room_id)
    if room is None:
        raise _not_found()
    return room


async def _get_participant(
    session: AsyncSession, participant_id: uuid.UUID
) -> ArenaParticipant:
    participant = await session.get(ArenaParticipant, participant_id)
    if participant is None:
        raise _not_found("Arena participant not found")
    return participant


async def _count_players(session: AsyncSession, room_id: uuid.UUID) -> int:
    result = await session.execute(
        select(func.count())
        .select_from(ArenaParticipant)
        .where(
            ArenaParticipant.room_id == room_id,
            ArenaParticipant.role == "player",
            ArenaParticipant.status.in_(PRESENT_PARTICIPANT_STATUSES),
        )
    )
    return int(result.scalar_one() or 0)


async def _count_spectators(session: AsyncSession, room_id: uuid.UUID) -> int:
    result = await session.execute(
        select(func.count())
        .select_from(ArenaParticipant)
        .where(
            ArenaParticipant.room_id == room_id,
            ArenaParticipant.role == "spectator",
            ArenaParticipant.status.in_(PRESENT_PARTICIPANT_STATUSES),
        )
    )
    return int(result.scalar_one() or 0)


async def _display_name_taken(
    session: AsyncSession,
    room_id: uuid.UUID,
    display_name: str,
    exclude_id: Optional[uuid.UUID] = None,
) -> bool:
    result = await session.execute(
        select(ArenaParticipant).where(
            ArenaParticipant.room_id == room_id,
            ArenaParticipant.status.notin_(("left", "kicked")),
        )
    )
    target = display_name.casefold()
    for participant in result.scalars().all():
        if exclude_id is not None and participant.id == exclude_id:
            continue
        if participant.display_name.casefold() == target:
            return True
    return False


def _serialize_participant(
    participant: ArenaParticipant,
) -> ArenaParticipantResponse:
    return ArenaParticipantResponse(
        id=participant.id,
        display_name=participant.display_name,
        role=participant.role,  # type: ignore[arg-type]
        status=participant.status,
        is_ready=participant.is_ready,
        joined_at=participant.joined_at,
        score=participant.score,
    )


async def room_snapshot(
    session: AsyncSession,
    room: ArenaRoom,
    viewer: Optional[ArenaParticipant] = None,
) -> ArenaRoomResponse:
    """Build a room snapshot, optionally including the viewer's own answer."""
    version = await session.get(ArenaQuizVersion, room.version_id)
    result = await session.execute(
        select(ArenaParticipant)
        .where(ArenaParticipant.room_id == room.id)
        .order_by(ArenaParticipant.joined_at)
    )
    participants = list(result.scalars().all())
    host = next((item for item in participants if item.role == "host"), None)

    phase = room.phase or "lobby"
    if room.status in {"ended", "cancelled"}:
        phase = "ended"
    elif room.status == "lobby":
        phase = "lobby"

    question_data = None
    reveal_data = None
    answer_data = None
    answered_count = 0

    has_question = (
        room.started_at is not None
        and room.total_questions > 0
        and 0 <= room.current_question_index < room.total_questions
        and phase in {"question", "reveal", "ended"}
    )
    if has_question:
        row = (
            await session.execute(
                select(ArenaQuestion, ArenaAnswerKey)
                .join(
                    ArenaAnswerKey,
                    ArenaAnswerKey.question_id == ArenaQuestion.id,
                )
                .where(
                    ArenaQuestion.version_id == room.version_id,
                    ArenaQuestion.position == room.current_question_index + 1,
                )
            )
        ).first()
        if row is not None:
            question, answer_key = row
            question_data = _gameplay_question(room, question)
            if phase in {"reveal", "ended"}:
                reveal_data = _gameplay_reveal(room, question, answer_key)
            answered_count = int(
                (
                    await session.execute(
                        select(func.count())
                        .select_from(ArenaAnswer)
                        .where(
                            ArenaAnswer.room_id == room.id,
                            ArenaAnswer.question_index == room.current_question_index,
                        )
                    )
                ).scalar_one()
                or 0
            )
            if viewer is not None:
                answer = (
                    await session.execute(
                        select(ArenaAnswer).where(
                            ArenaAnswer.room_id == room.id,
                            ArenaAnswer.participant_id == viewer.id,
                            ArenaAnswer.question_index
                            == room.current_question_index,
                        )
                    )
                ).scalars().first()
                if answer is not None:
                    revealed = phase in {"reveal", "ended"}
                    answer_data = ArenaAnswerState(
                        question_index=answer.question_index,
                        selected_option_id=answer.selected_option_id,
                        is_correct=answer.is_correct if revealed else None,
                        points=answer.points if revealed else None,
                        time_ms=answer.time_ms,
                        submitted_at=answer.submitted_at,
                    )

    event_meta = (room.settings or {}).get("event")
    event_info = ArenaRoomEventInfo(**event_meta) if event_meta else None

    return ArenaRoomResponse(
        id=room.id,
        pin=room.pin,
        status=room.status,  # type: ignore[arg-type]
        phase=phase,  # type: ignore[arg-type]
        mode=room.mode,  # type: ignore[arg-type]
        title=room.title,
        quiz_id=room.quiz_id,
        version_id=room.version_id,
        version_number=version.version_number if version else 0,
        total_questions=room.total_questions,
        current_question_index=room.current_question_index,
        lobby_locked=room.lobby_locked,
        settings=_settings_response(room),
        host=ArenaRoomHostResponse(
            id=host.id if host else room.host_user_id,
            display_name=host.display_name if host else "Host",
        ),
        event=event_info,
        participants=[_serialize_participant(item) for item in participants],
        question=question_data,
        reveal=reveal_data,
        my_answer=answer_data,
        answered_count=answered_count,
        server_time=_utcnow(),
        phase_ends_at=_as_utc(room.phase_ends_at),
        created_at=room.created_at,
        started_at=room.started_at,
        ended_at=room.ended_at,
    )


def add_room_event(
    session: AsyncSession,
    room: ArenaRoom,
    event_type: str,
    snapshot: ArenaRoomResponse,
    **extra: object,
) -> ArenaEvent:
    """Append an event whose payload carries the latest full snapshot."""
    event = ArenaEvent(
        room_id=room.id,
        event_type=event_type,
        payload={
            "room_id": str(room.id),
            "snapshot": snapshot.model_dump(mode="json"),
            **extra,
        },
    )
    session.add(event)
    return event


async def latest_event_id(session: AsyncSession, room_id: uuid.UUID) -> int:
    result = await session.execute(
        select(func.max(ArenaEvent.id)).where(ArenaEvent.room_id == room_id)
    )
    return int(result.scalar_one_or_none() or 0)


async def events_after(
    session: AsyncSession,
    room_id: uuid.UUID,
    event_id: int,
    limit: int = 100,
) -> list[ArenaEvent]:
    result = await session.execute(
        select(ArenaEvent)
        .where(ArenaEvent.room_id == room_id, ArenaEvent.id > event_id)
        .order_by(ArenaEvent.id)
        .limit(limit)
    )
    return list(result.scalars().all())


def _host_participant(participant: ArenaParticipant) -> None:
    if participant.role != "host":
        raise _forbidden("Only the host can perform this action")


async def create_room(
    session: AsyncSession,
    host: User,
    request: ArenaRoomCreateRequest,
    *,
    event_config: Optional[dict] = None,
) -> tuple[ArenaRoom, ArenaParticipant, ArenaRoomResponse]:
    quiz = await session.get(ArenaQuiz, request.quiz_id)
    if quiz is None or quiz.owner_id != host.id:
        raise _not_found("Arena quiz not found")
    if quiz.status == "archived":
        raise _conflict("Archived quizzes cannot host a room")
    if not quiz.current_version_id:
        raise _conflict("Publish the quiz before hosting a room")

    version = await session.get(ArenaQuizVersion, quiz.current_version_id)
    if version is None or version.status != "published":
        raise _conflict("The published quiz version is unavailable")

    if event_config is None:
        active_result = await session.execute(
            select(func.count())
            .select_from(ArenaRoom)
            .where(
                ArenaRoom.host_user_id == host.id,
                ArenaRoom.status.in_(ACTIVE_ROOM_STATUSES),
            )
        )
        if int(active_result.scalar_one() or 0) >= room_limit_for(host):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=ErrorDetail(
                    code=ErrorCode.TIER_LIMIT_EXCEEDED,
                    message=(
                        "Your plan allows at most "
                        f"{room_limit_for(host)} active Arena rooms"
                    ),
                    recoverable=True,
                ).model_dump(),
            )

    event_meta: Optional[dict] = None
    if event_config is not None:
        event_meta = {
            "event_id": event_config.get("event_id"),
            "title": event_config.get("event_title") or event_config.get("title"),
            "description": event_config.get("event_description"),
            "category": event_config.get("event_category"),
            "logo_url": event_config.get("event_logo_url"),
            "banner_url": event_config.get("event_banner_url"),
            "display_mode": event_config.get("display_mode") or "full",
            "access_mode": event_config.get("access_mode") or "public",
            "invite_required": bool(event_config.get("invite_required")),
        }

    title = (event_config or {}).get("title") or quiz.title
    total_questions = version.question_count
    if event_config and event_config.get("total_questions"):
        total_questions = max(
            1, min(int(event_config["total_questions"]), version.question_count)
        )
    max_players = (
        int(event_config.get("max_players") or max_players_for(host))
        if event_config
        else max_players_for(host)
    )

    room_settings = {
        "question_timer_seconds": request.question_timer_seconds,
        "auto_advance": request.auto_advance,
        "reveal_pause_seconds": request.reveal_pause_seconds,
        "allow_late_join": request.allow_late_join,
        "late_join_cutoff_pct": request.late_join_cutoff_pct,
        "time_multiplier_pct": int(request.time_multiplier_pct),
        "max_players": max_players,
        "max_spectators": settings.ARENA_MAX_SPECTATORS,
    }
    if event_meta is not None:
        room_settings["event"] = event_meta

    room = ArenaRoom(
        quiz_id=quiz.id,
        version_id=version.id,
        host_user_id=host.id,
        pin=await _generate_pin(session),
        title=title[:120],
        mode=request.mode,
        status="lobby",
        phase="lobby",
        settings=room_settings,
        lobby_locked=False,
        total_questions=total_questions,
    )
    session.add(room)
    await session.flush()

    display_name = (host.full_name or host.email.split("@", 1)[0] or "Host").strip()
    display_name = display_name[:24] or "Host"
    participant = ArenaParticipant(
        room_id=room.id,
        user_id=host.id,
        display_name=display_name,
        role="host",
        status="connected",
        is_ready=True,
    )
    session.add(participant)
    await session.flush()

    snapshot = await room_snapshot(session, room)
    add_room_event(
        session,
        room,
        "room.created",
        snapshot,
        participant_id=str(participant.id),
    )
    await session.flush()
    return room, participant, snapshot


async def rematch_room(
    session: AsyncSession,
    host: User,
    room_id: uuid.UUID,
) -> tuple[ArenaRoom, ArenaParticipant, ArenaRoomResponse]:
    previous = await _get_room(session, room_id)
    if previous.host_user_id != host.id:
        raise _not_found()
    if previous.status not in {"ended", "cancelled"}:
        raise _conflict("Only a finished room can start a rematch")

    active_result = await session.execute(
        select(func.count())
        .select_from(ArenaRoom)
        .where(
            ArenaRoom.host_user_id == host.id,
            ArenaRoom.status.in_(ACTIVE_ROOM_STATUSES),
        )
    )
    if int(active_result.scalar_one() or 0) >= room_limit_for(host):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=ErrorDetail(
                code=ErrorCode.TIER_LIMIT_EXCEEDED,
                message=(
                    "Your plan allows at most "
                    f"{room_limit_for(host)} active Arena rooms"
                ),
                recoverable=True,
            ).model_dump(),
        )

    previous_settings = _normalized_settings(previous)
    config = _default_settings(host)
    for field in (
        "question_timer_seconds",
        "auto_advance",
        "reveal_pause_seconds",
        "allow_late_join",
        "late_join_cutoff_pct",
        "time_multiplier_pct",
    ):
        config[field] = previous_settings[field]

    room = ArenaRoom(
        quiz_id=previous.quiz_id,
        version_id=previous.version_id,
        host_user_id=host.id,
        pin=await _generate_pin(session),
        title=previous.title,
        mode=previous.mode,
        status="lobby",
        phase="lobby",
        settings=config,
        lobby_locked=False,
        current_question_index=0,
        total_questions=previous.total_questions,
    )
    session.add(room)
    await session.flush()

    display_name = (host.full_name or host.email.split("@", 1)[0] or "Host").strip()
    display_name = display_name[:24] or "Host"
    participant = ArenaParticipant(
        room_id=room.id,
        user_id=host.id,
        display_name=display_name,
        role="host",
        status="connected",
        is_ready=True,
    )
    session.add(participant)
    await session.flush()

    snapshot = await room_snapshot(session, room)
    add_room_event(
        session,
        room,
        "room.created",
        snapshot,
        participant_id=str(participant.id),
        rematch_of_room_id=str(previous.id),
    )
    await session.flush()
    return room, participant, snapshot


async def join_room(
    session: AsyncSession,
    user: Optional[User],
    request: ArenaRoomJoinRequest,
) -> tuple[ArenaRoom, ArenaParticipant, ArenaRoomResponse]:
    result = await session.execute(select(ArenaRoom).where(ArenaRoom.pin == request.pin))
    room = result.scalars().first()
    if room is None:
        raise _not_found("No room matches that PIN")
    if room.status in {"ended", "cancelled"}:
        raise _conflict("This room is no longer accepting participants")
    if room.lobby_locked and room.status == "lobby":
        raise _forbidden("The lobby is locked")

    config = _normalized_settings(room)
    if room.status == "live":
        if not config["allow_late_join"]:
            raise _conflict("Late joining is disabled for this room")
        if room.total_questions > 0:
            progress = (room.current_question_index / room.total_questions) * 100
            if progress > config["late_join_cutoff_pct"]:
                raise _conflict("The late-join cutoff has passed")

    if room.mode == "event":
        from app.arena.services import events as event_service

        event = await event_service.event_for_room(session, room.id)
        if event is not None and event.access_mode == "private":
            provided = (request.invite_code or "").strip().upper()
            expected = (event.invite_code or "").upper()
            if not provided or provided != expected:
                raise _forbidden("A valid event invite code is required")

    existing: Optional[ArenaParticipant] = None
    if user is not None:
        existing_result = await session.execute(
            select(ArenaParticipant).where(
                ArenaParticipant.room_id == room.id,
                ArenaParticipant.user_id == user.id,
            )
        )
        existing = existing_result.scalars().first()
    if existing is None and request.guest_id:
        guest_result = await session.execute(
            select(ArenaParticipant).where(
                ArenaParticipant.room_id == room.id,
                ArenaParticipant.guest_id == request.guest_id,
            )
        )
        existing = guest_result.scalars().first()
        if existing is not None and user is not None and existing.user_id is None:
            existing.user_id = user.id

    if existing is not None:
        if existing.status == "kicked":
            raise _forbidden("You were removed from this room")
        if existing.status == "left":
            if existing.role != "host":
                existing.role = request.role
                existing.is_ready = False
        if await _display_name_taken(
            session, room.id, request.display_name, exclude_id=existing.id
        ):
            raise _conflict("That display name is already taken in this room")
        existing.display_name = request.display_name
        existing.status = "connected"
        existing.last_seen_at = _utcnow()
        existing.disconnected_at = None
        if request.guest_id and not existing.guest_id:
            existing.guest_id = request.guest_id
        session.add(existing)
        await session.flush()
        snapshot = await room_snapshot(session, room)
        add_room_event(
            session,
            room,
            "participant.rejoined",
            snapshot,
            participant_id=str(existing.id),
        )
        await session.flush()
        return room, existing, snapshot

    if await _display_name_taken(session, room.id, request.display_name):
        raise _conflict("That display name is already taken in this room")

    if request.role == "player":
        if await _count_players(session, room.id) >= int(config["max_players"]):
            raise _conflict("This room's player slots are full")
    else:
        if await _count_spectators(session, room.id) >= int(config["max_spectators"]):
            raise _conflict("This room's spectator slots are full")

    participant = ArenaParticipant(
        room_id=room.id,
        user_id=user.id if user is not None else None,
        guest_id=request.guest_id,
        display_name=request.display_name,
        role=request.role,
        status="connected",
        is_ready=False,
    )
    session.add(participant)
    await session.flush()

    snapshot = await room_snapshot(session, room)
    add_room_event(
        session,
        room,
        "participant.joined",
        snapshot,
        participant_id=str(participant.id),
        role=participant.role,
    )
    await session.flush()
    return room, participant, snapshot


async def get_room_snapshot(
    session: AsyncSession,
    room: ArenaRoom,
    viewer: Optional[ArenaParticipant] = None,
) -> ArenaRoomResponse:
    return await room_snapshot(session, room, viewer=viewer)


async def update_room_settings(
    session: AsyncSession,
    participant: ArenaParticipant,
    request: ArenaRoomSettingsUpdateRequest,
) -> ArenaRoomResponse:
    _host_participant(participant)
    room = await _get_room(session, participant.room_id)
    if room.status != "lobby":
        raise _conflict("Room settings are frozen after the game starts")

    config = _normalized_settings(room)
    provided = request.model_fields_set
    for field in (
        "question_timer_seconds",
        "auto_advance",
        "reveal_pause_seconds",
        "allow_late_join",
        "late_join_cutoff_pct",
        "time_multiplier_pct",
    ):
        if field in provided and getattr(request, field) is not None:
            config[field] = getattr(request, field)
    if "lobby_locked" in provided and request.lobby_locked is not None:
        room.lobby_locked = bool(request.lobby_locked)

    room.settings = config
    room.updated_at = _utcnow()
    session.add(room)
    await session.flush()

    snapshot = await room_snapshot(session, room)
    add_room_event(session, room, "room.updated", snapshot)
    await session.flush()
    return snapshot


async def start_room(
    session: AsyncSession,
    participant: ArenaParticipant,
) -> ArenaRoomResponse:
    _host_participant(participant)
    room = await _get_room(session, participant.room_id)
    if room.status != "lobby":
        raise _conflict("Only a lobby room can be started")
    if await _count_players(session, room.id) < 1:
        raise _conflict("At least one player must join before starting")
    if room.total_questions < 1:
        raise _conflict("This quiz has no questions")

    room.status = "live"
    room.phase = "lobby"
    room.lobby_locked = True
    room.started_at = _utcnow()
    room.current_question_index = 0
    room.updated_at = _utcnow()
    session.add(room)
    await session.flush()

    snapshot = await room_snapshot(session, room)
    add_room_event(session, room, "room.started", snapshot)
    await session.flush()

    from app.arena.services import gameplay

    return await gameplay.open_question(session, room, index=0)


async def pause_room(
    session: AsyncSession,
    participant: ArenaParticipant,
) -> ArenaRoomResponse:
    _host_participant(participant)
    room = await _get_room(session, participant.room_id)
    if room.status == "paused":
        return await room_snapshot(session, room, viewer=participant)
    if room.status != "live":
        raise _conflict("Only a live room can be paused")
    if room.phase not in {"question", "reveal"}:
        raise _conflict("There is no active question to pause")

    now = _utcnow()
    room.status = "paused"
    room.updated_at = now
    session.add(room)
    await session.flush()

    snapshot = await room_snapshot(session, room)
    add_room_event(
        session,
        room,
        "room.paused",
        snapshot,
        paused_at=now.isoformat(),
    )
    await session.flush()
    return await room_snapshot(session, room, viewer=participant)


async def resume_room(
    session: AsyncSession,
    participant: ArenaParticipant,
) -> ArenaRoomResponse:
    _host_participant(participant)
    room = await _get_room(session, participant.room_id)
    if room.status == "live":
        return await room_snapshot(session, room, viewer=participant)
    if room.status != "paused":
        raise _conflict("Only a paused room can be resumed")

    now = _utcnow()
    paused_at = _as_utc(room.updated_at) or now
    pause_delta = max(timedelta(0), now - paused_at)
    for field in (
        "question_started_at",
        "question_ends_at",
        "question_revealed_at",
        "phase_ends_at",
    ):
        value = _as_utc(getattr(room, field))
        if value is not None:
            setattr(room, field, value + pause_delta)

    room.status = "live"
    room.updated_at = now
    session.add(room)
    await session.flush()

    snapshot = await room_snapshot(session, room)
    add_room_event(
        session,
        room,
        "room.resumed",
        snapshot,
        paused_seconds=round(pause_delta.total_seconds(), 3),
    )
    await session.flush()
    return await room_snapshot(session, room, viewer=participant)


async def cancel_room(
    session: AsyncSession,
    participant: ArenaParticipant,
) -> ArenaRoomResponse:
    _host_participant(participant)
    room = await _get_room(session, participant.room_id)
    if room.status == "cancelled":
        return await room_snapshot(session, room, viewer=participant)
    if room.status == "ended":
        raise _conflict("Ended rooms cannot be cancelled")

    now = _utcnow()
    room.status = "cancelled"
    room.phase = "ended"
    room.ended_at = now
    room.phase_ends_at = None
    room.updated_at = now
    session.add(room)
    await session.flush()

    snapshot = await room_snapshot(session, room)
    add_room_event(session, room, "room.cancelled", snapshot)
    await session.flush()
    return await room_snapshot(session, room, viewer=participant)


async def end_room(
    session: AsyncSession,
    participant: ArenaParticipant,
) -> ArenaRoomResponse:
    _host_participant(participant)
    room = await _get_room(session, participant.room_id)
    if room.status in {"ended", "cancelled"}:
        return await room_snapshot(session, room, viewer=participant)

    from app.arena.services import gameplay

    return await gameplay.finish_room(session, room, updated_by=participant)


async def kick_participant(
    session: AsyncSession,
    participant: ArenaParticipant,
    target_id: uuid.UUID,
) -> ArenaRoomResponse:
    _host_participant(participant)
    room = await _get_room(session, participant.room_id)
    if room.status in {"ended", "cancelled"}:
        raise _conflict("This room has ended")

    target = await _get_participant(session, target_id)
    if target.room_id != room.id:
        raise _not_found("Arena participant not found")
    if target.role == "host":
        raise _bad_request("The host cannot be removed")

    target.status = "kicked"
    target.disconnected_at = _utcnow()
    session.add(target)
    await session.flush()

    snapshot = await room_snapshot(session, room)
    add_room_event(
        session,
        room,
        "participant.kicked",
        snapshot,
        participant_id=str(target.id),
    )
    await session.flush()
    return snapshot


async def set_ready(
    session: AsyncSession,
    participant: ArenaParticipant,
    ready: bool,
) -> ArenaRoomResponse:
    if participant.role != "player":
        raise _forbidden("Only players can ready up")
    room = await _get_room(session, participant.room_id)
    if room.status != "lobby":
        raise _conflict("Ready status can only change in the lobby")

    participant.is_ready = ready
    participant.last_seen_at = _utcnow()
    session.add(participant)
    await session.flush()

    snapshot = await room_snapshot(session, room)
    add_room_event(
        session,
        room,
        "participant.ready",
        snapshot,
        participant_id=str(participant.id),
        ready=ready,
    )
    await session.flush()
    return snapshot


async def leave_room(
    session: AsyncSession,
    participant: ArenaParticipant,
) -> ArenaRoomResponse:
    room = await _get_room(session, participant.room_id)
    participant.status = "left"
    participant.disconnected_at = _utcnow()
    session.add(participant)

    if participant.role == "host":
        room.status = "ended"
        room.phase = "ended"
        room.ended_at = _utcnow()
        room.phase_ends_at = None
        room.updated_at = _utcnow()
        session.add(room)
        await session.flush()
        snapshot = await room_snapshot(session, room)
        add_room_event(session, room, "room.ended", snapshot)
    else:
        room.updated_at = _utcnow()
        session.add(room)
        await session.flush()
        snapshot = await room_snapshot(session, room)
        add_room_event(
            session,
            room,
            "participant.left",
            snapshot,
            participant_id=str(participant.id),
        )

    await session.flush()
    return snapshot


async def mark_connected(
    session: AsyncSession,
    participant_id: uuid.UUID,
) -> Optional[ArenaRoomResponse]:
    participant = await session.get(ArenaParticipant, participant_id)
    if participant is None or participant.status in {"kicked", "left"}:
        return None
    room = await session.get(ArenaRoom, participant.room_id)
    if room is None or room.status in {"ended", "cancelled"}:
        return None

    participant.status = "connected"
    participant.last_seen_at = _utcnow()
    participant.disconnected_at = None
    session.add(participant)
    await session.flush()

    snapshot = await room_snapshot(session, room)
    add_room_event(
        session,
        room,
        "participant.connected",
        snapshot,
        participant_id=str(participant.id),
    )
    await session.flush()
    return await room_snapshot(session, room, viewer=participant)


async def mark_disconnected(
    session: AsyncSession,
    participant_id: uuid.UUID,
) -> Optional[ArenaRoomResponse]:
    participant = await session.get(ArenaParticipant, participant_id)
    if participant is None or participant.status != "connected":
        return None
    room = await session.get(ArenaRoom, participant.room_id)
    if room is None or room.status in {"ended", "cancelled"}:
        return None

    participant.status = "disconnected"
    participant.last_seen_at = _utcnow()
    participant.disconnected_at = _utcnow()
    session.add(participant)
    await session.flush()

    snapshot = await room_snapshot(session, room)
    add_room_event(
        session,
        room,
        "participant.disconnected",
        snapshot,
        participant_id=str(participant.id),
    )
    await session.flush()
    return snapshot


async def hosted_rooms(
    session: AsyncSession,
    host: User,
    limit: int = 20,
) -> ArenaRoomListResponse:
    result = await session.execute(
        select(ArenaRoom)
        .where(ArenaRoom.host_user_id == host.id)
        .order_by(ArenaRoom.created_at.desc())
        .limit(limit)
    )
    rooms = list(result.scalars().all())
    items: list[ArenaRoomSummary] = []
    for room in rooms:
        items.append(
            ArenaRoomSummary(
                id=room.id,
                pin=room.pin,
                status=room.status,  # type: ignore[arg-type]
                mode=room.mode,  # type: ignore[arg-type]
                title=room.title,
                total_questions=room.total_questions,
                players_count=await _count_players(session, room.id),
                spectators_count=await _count_spectators(session, room.id),
                created_at=room.created_at,
                started_at=room.started_at,
                ended_at=room.ended_at,
            )
        )
    return ArenaRoomListResponse(items=items, total=len(items))


def ws_ticket_for(participant: ArenaParticipant) -> ArenaRoomTicketResponse:
    ticket = create_ws_ticket(
        participant_id=participant.id,
        room_id=participant.room_id,
        role=participant.role,
        display_name=participant.display_name,
        guest_id=participant.guest_id,
    )
    return ArenaRoomTicketResponse(
        ws_ticket=ticket,
        expires_in_seconds=settings.ARENA_WS_TICKET_TTL_SECONDS,
    )


async def room_for_participant(
    session: AsyncSession,
    participant: ArenaParticipant,
) -> ArenaRoom:
    return await _get_room(session, participant.room_id)


async def hosted_room_for(
    session: AsyncSession,
    host: User,
    room_id: uuid.UUID,
) -> ArenaRoom:
    room = await _get_room(session, room_id)
    if room.host_user_id != host.id:
        raise _not_found()
    return room


__all__ = [
    "room_limit_for",
    "max_players_for",
    "effective_question_seconds",
    "room_snapshot",
    "create_room",
    "rematch_room",
    "join_room",
    "get_room_snapshot",
    "update_room_settings",
    "start_room",
    "pause_room",
    "resume_room",
    "cancel_room",
    "end_room",
    "kick_participant",
    "set_ready",
    "leave_room",
    "mark_connected",
    "mark_disconnected",
    "hosted_rooms",
    "ws_ticket_for",
    "room_for_participant",
    "hosted_room_for",
    "latest_event_id",
    "events_after",
]
