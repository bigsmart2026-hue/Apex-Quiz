"""Event Arena definition lifecycle.

An event definition is the organizer-facing wrapper around the existing Arena
room engine. Publishing creates (or reuses) a normal lobby room so gameplay,
scoring, timers, WebSocket fan-out, results, and nicknames all keep using the
already-tested Arena infrastructure.
"""
import secrets
import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.arena.event_schemas import (
    ArenaEventCreateRequest,
    ArenaEventDetail,
    ArenaEventListResponse,
    ArenaEventSettings,
    ArenaEventSummary,
    ArenaEventUpdateRequest,
)
from app.arena.models import (
    ArenaEventDefinition,
    ArenaParticipant,
    ArenaQuiz,
    ArenaQuizVersion,
    ArenaResultClaim,
    ArenaRoom,
)
from app.arena.room_schemas import ArenaRoomCreateRequest, ArenaRoomSessionResponse
from app.arena.services import results, rooms
from app.arena.services.tokens import create_participant_token
from app.config.settings import get_settings
from app.models.database import User
from app.schemas.common import ErrorCode, ErrorDetail


settings = get_settings()

ACTIVE_ROOM_STATUSES = ("lobby", "live", "paused")
TERMINAL_EVENT_STATUSES = ("ended", "cancelled")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _not_found(message: str = "Event not found") -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=message)


def _conflict(message: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=message)


def _forbidden(message: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=message)


def _bad_request(message: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=message)


def event_max_players_for(user: User) -> int:
    """Event rooms support larger audiences than regular Arena rooms."""
    return (
        settings.ARENA_EVENT_MAX_PLAYERS_PREMIUM
        if user.is_paid
        else settings.ARENA_EVENT_MAX_PLAYERS_FREE
    )


def event_question_limit_for(user: User) -> int:
    return (
        settings.ARENA_EVENT_MAX_QUESTIONS_PREMIUM
        if user.is_paid
        else settings.ARENA_EVENT_MAX_QUESTIONS_FREE
    )


def _default_settings(user: User) -> dict:
    return {
        "question_timer_seconds": settings.ARENA_DEFAULT_QUESTION_TIMER_SECONDS,
        "auto_advance": False,
        "reveal_pause_seconds": 3,
        "allow_late_join": True,
        "late_join_cutoff_pct": settings.ARENA_DEFAULT_LATE_JOIN_CUTOFF_PCT,
        "time_multiplier_pct": 0,
        "question_count": 20,
        "answering_mode": "together",
        "max_players": event_max_players_for(user),
    }


def _normalized_settings(event: ArenaEventDefinition) -> dict:
    merged = {**_default_settings_for_event(), **(event.settings or {})}
    if merged.get("time_multiplier_pct") not in (0, 25, 50):
        merged["time_multiplier_pct"] = 0
    return merged


def _default_settings_for_event() -> dict:
    return {
        "question_timer_seconds": settings.ARENA_DEFAULT_QUESTION_TIMER_SECONDS,
        "auto_advance": False,
        "reveal_pause_seconds": 3,
        "allow_late_join": True,
        "late_join_cutoff_pct": settings.ARENA_DEFAULT_LATE_JOIN_CUTOFF_PCT,
        "time_multiplier_pct": 0,
        "question_count": 20,
        "answering_mode": "together",
        "max_players": settings.ARENA_EVENT_MAX_PLAYERS_FREE,
    }


def _settings_model(event: ArenaEventDefinition) -> ArenaEventSettings:
    return ArenaEventSettings(**_normalized_settings(event))


def _validate_settings(user: User, payload: ArenaEventSettings) -> None:
    limit = event_question_limit_for(user)
    if payload.question_count is not None and payload.question_count > limit:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=ErrorDetail(
                code=ErrorCode.TIER_LIMIT_EXCEEDED,
                message=f"Your plan allows at most {limit} questions per event",
                recoverable=True,
            ).model_dump(),
        )
    if payload.max_players is not None and payload.max_players > event_max_players_for(user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=ErrorDetail(
                code=ErrorCode.TIER_LIMIT_EXCEEDED,
                message=(
                    "Your plan allows at most "
                    f"{event_max_players_for(user)} event participants"
                ),
                recoverable=True,
            ).model_dump(),
        )


async def _generate_invite_code(session: AsyncSession) -> str:
    length = max(6, min(int(settings.ARENA_EVENT_INVITE_CODE_LENGTH), 16))
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    for _ in range(25):
        code = "".join(secrets.choice(alphabet) for _ in range(length))
        result = await session.execute(
            select(ArenaEventDefinition.id).where(
                ArenaEventDefinition.invite_code == code
            )
        )
        if result.first() is None:
            return code
    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="Unable to allocate an event invite code right now",
    )


async def _get_event(
    session: AsyncSession,
    event_id: uuid.UUID,
    host: User,
) -> ArenaEventDefinition:
    event = await session.get(ArenaEventDefinition, event_id)
    if event is None or event.host_user_id != host.id:
        raise _not_found()
    return event


async def _event_quiz(
    session: AsyncSession, event: ArenaEventDefinition
) -> Optional[ArenaQuiz]:
    return await session.get(ArenaQuiz, event.quiz_id)


async def _event_room(
    session: AsyncSession, event: ArenaEventDefinition
) -> Optional[ArenaRoom]:
    if event.room_id is None:
        return None
    return await session.get(ArenaRoom, event.room_id)


async def _participant_count(
    session: AsyncSession, room_id: Optional[uuid.UUID]
) -> int:
    if room_id is None:
        return 0
    result = await session.execute(
        select(func.count())
        .select_from(ArenaParticipant)
        .where(
            ArenaParticipant.room_id == room_id,
            ArenaParticipant.role == "player",
            ArenaParticipant.status.notin_(("left", "kicked")),
        )
    )
    return int(result.scalar_one() or 0)


def _join_path(event: ArenaEventDefinition, room: Optional[ArenaRoom]) -> Optional[str]:
    if room is None:
        return None
    path = f"/arena/join?pin={room.pin}&event={event.id}"
    if event.access_mode == "private" and event.invite_code:
        path = f"{path}&code={event.invite_code}"
    return path


async def _summary(
    session: AsyncSession, event: ArenaEventDefinition
) -> ArenaEventSummary:
    quiz = await _event_quiz(session, event)
    room = await _event_room(session, event)
    if room is not None:
        await sync_event_status(session, event, room)
    return ArenaEventSummary(
        id=event.id,
        title=event.title,
        description=event.description,
        category=event.category,
        status=event.status,  # type: ignore[arg-type]
        access_mode=event.access_mode,  # type: ignore[arg-type]
        display_mode=event.display_mode,  # type: ignore[arg-type]
        quiz_id=event.quiz_id,
        quiz_title=quiz.title if quiz else None,
        version_id=event.version_id,
        question_count=(
            room.total_questions
            if room is not None
            else int(_normalized_settings(event).get("question_count") or 0)
        ),
        room_id=event.room_id,
        pin=room.pin if room else None,
        join_path=_join_path(event, room),
        participant_count=await _participant_count(session, event.room_id),
        created_at=event.created_at,
        updated_at=event.updated_at,
        published_at=event.published_at,
        ended_at=event.ended_at,
    )


async def _detail(
    session: AsyncSession, event: ArenaEventDefinition
) -> ArenaEventDetail:
    summary = await _summary(session, event)
    room = await _event_room(session, event)
    return ArenaEventDetail(
        **summary.model_dump(),
        logo_url=event.logo_url,
        banner_url=event.banner_url,
        settings=_settings_model(event),
        invite_code=event.invite_code,
        room_status=room.status if room else None,
        room_phase=room.phase if room else None,
        started_at=room.started_at if room else None,
    )


async def create_event(
    session: AsyncSession,
    host: User,
    request: ArenaEventCreateRequest,
) -> ArenaEventDetail:
    quiz = await session.get(ArenaQuiz, request.quiz_id)
    if quiz is None or quiz.owner_id != host.id:
        raise _not_found("Arena quiz not found")
    if quiz.status == "archived":
        raise _conflict("Archived quizzes cannot be used for an event")

    _validate_settings(host, request.settings)

    invite_code = None
    if request.access_mode == "private":
        invite_code = await _generate_invite_code(session)

    event = ArenaEventDefinition(
        host_user_id=host.id,
        quiz_id=quiz.id,
        title=request.title,
        description=request.description,
        category=request.category,
        logo_url=request.logo_url,
        banner_url=request.banner_url,
        access_mode=request.access_mode,
        invite_code=invite_code,
        display_mode=request.display_mode,
        status="draft",
        settings=request.settings.model_dump(),
    )
    session.add(event)
    await session.flush()

    from app.arena.services.content import add_audit_log

    add_audit_log(
        session,
        actor_user_id=host.id,
        action="event.created",
        target_type="arena_event",
        target_id=str(event.id),
        details={"quiz_id": str(quiz.id)},
    )
    await session.flush()
    return await _detail(session, event)


async def list_events(
    session: AsyncSession,
    host: User,
    *,
    limit: int = 20,
    offset: int = 0,
    status_filter: Optional[str] = None,
) -> ArenaEventListResponse:
    query = select(ArenaEventDefinition).where(
        ArenaEventDefinition.host_user_id == host.id
    )
    if status_filter:
        query = query.where(ArenaEventDefinition.status == status_filter)
    total = int(
        (
            await session.execute(
                select(func.count()).select_from(query.subquery())
            )
        ).scalar_one()
        or 0
    )
    events = list(
        (
            await session.execute(
                query.order_by(ArenaEventDefinition.updated_at.desc())
                .offset(offset)
                .limit(limit)
            )
        ).scalars().all()
    )
    items = [await _summary(session, event) for event in events]
    return ArenaEventListResponse(
        items=items, total=total, limit=limit, offset=offset
    )


async def get_event(
    session: AsyncSession,
    host: User,
    event_id: uuid.UUID,
) -> ArenaEventDetail:
    event = await _get_event(session, event_id, host)
    return await _detail(session, event)


async def update_event(
    session: AsyncSession,
    host: User,
    event_id: uuid.UUID,
    request: ArenaEventUpdateRequest,
) -> ArenaEventDetail:
    event = await _get_event(session, event_id, host)
    if event.status in TERMINAL_EVENT_STATUSES:
        raise _conflict("Finished events can no longer be edited")

    room = await _event_room(session, event)
    locked = room is not None and room.status in {"live", "paused"}

    provided = request.model_fields_set
    if "quiz_id" in provided and request.quiz_id is not None:
        if locked:
            raise _conflict("The quiz cannot change after the event starts")
        quiz = await session.get(ArenaQuiz, request.quiz_id)
        if quiz is None or quiz.owner_id != host.id:
            raise _not_found("Arena quiz not found")
        if quiz.status == "archived":
            raise _conflict("Archived quizzes cannot be used for an event")
        event.quiz_id = quiz.id
        event.version_id = None

    if "settings" in provided and request.settings is not None:
        if locked:
            raise _conflict("Event settings are frozen after the event starts")
        _validate_settings(host, request.settings)
        event.settings = request.settings.model_dump()

    if "access_mode" in provided and request.access_mode is not None:
        if locked:
            raise _conflict("Access settings are frozen after the event starts")
        event.access_mode = request.access_mode
        if request.access_mode == "private" and not event.invite_code:
            event.invite_code = await _generate_invite_code(session)
        elif request.access_mode == "public":
            event.invite_code = None

    if "display_mode" in provided and request.display_mode is not None:
        if locked:
            raise _conflict("Display mode is frozen after the event starts")
        event.display_mode = request.display_mode

    for field in ("title", "description", "category", "logo_url", "banner_url"):
        if field in provided:
            setattr(event, field, getattr(request, field))

    event.updated_at = _utcnow()
    session.add(event)
    await session.flush()

    from app.arena.services.content import add_audit_log

    add_audit_log(
        session,
        actor_user_id=host.id,
        action="event.updated",
        target_type="arena_event",
        target_id=str(event.id),
        details={"fields": sorted(provided)},
    )
    await session.flush()
    return await _detail(session, event)


async def delete_event(
    session: AsyncSession,
    host: User,
    event_id: uuid.UUID,
) -> str:
    event = await _get_event(session, event_id, host)
    if event.room_id is not None:
        raise _conflict("Published events cannot be deleted")
    await session.delete(event)
    await session.flush()

    from app.arena.services.content import add_audit_log

    add_audit_log(
        session,
        actor_user_id=host.id,
        action="event.deleted",
        target_type="arena_event",
        target_id=str(event_id),
    )
    await session.flush()
    return "deleted"


async def _host_participant(
    session: AsyncSession, room_id: uuid.UUID, host_id: uuid.UUID
) -> Optional[ArenaParticipant]:
    result = await session.execute(
        select(ArenaParticipant).where(
            ArenaParticipant.room_id == room_id,
            ArenaParticipant.user_id == host_id,
            ArenaParticipant.role == "host",
        )
    )
    return result.scalars().first()


def _session_response(
    participant: ArenaParticipant,
    snapshot,
) -> ArenaRoomSessionResponse:
    participant_data = next(
        item for item in snapshot.participants if item.id == participant.id
    )
    token = create_participant_token(
        participant_id=participant.id,
        room_id=participant.room_id,
        role=participant.role,
        display_name=participant.display_name,
        guest_id=participant.guest_id,
    )
    return ArenaRoomSessionResponse(
        room=snapshot,
        participant=participant_data,
        participant_token=token,
        ws_ticket=rooms.ws_ticket_for(participant).ws_ticket,
    )


async def publish_event(
    session: AsyncSession,
    host: User,
    event_id: uuid.UUID,
) -> tuple[ArenaEventDefinition, ArenaRoom, ArenaParticipant, ArenaRoomSessionResponse]:
    event = await _get_event(session, event_id, host)
    if event.status in {"live", "paused"}:
        raise _conflict("This event is already running")
    if event.status in TERMINAL_EVENT_STATUSES:
        raise _conflict("Finished events cannot be republished")

    quiz = await session.get(ArenaQuiz, event.quiz_id)
    if quiz is None or quiz.owner_id != host.id:
        raise _not_found("Arena quiz not found")
    if quiz.status == "archived":
        raise _conflict("Archived quizzes cannot be used for an event")
    if not quiz.current_version_id:
        raise _conflict("Publish the quiz before publishing the event")

    version = await session.get(ArenaQuizVersion, quiz.current_version_id)
    if version is None or version.status != "published":
        raise _conflict("The published quiz version is unavailable")

    existing_room = await _event_room(session, event)
    if existing_room is not None and existing_room.status == "lobby":
        participant = await _host_participant(session, existing_room.id, host.id)
        if participant is None:
            raise _conflict("The event host participant is missing")
        snapshot = await rooms.room_snapshot(session, existing_room)
        event.status = "lobby"
        event.version_id = version.id
        event.published_at = event.published_at or _utcnow()
        event.updated_at = _utcnow()
        session.add(event)
        await session.flush()
        return event, existing_room, participant, _session_response(participant, snapshot)

    if existing_room is not None and existing_room.status in {"live", "paused"}:
        raise _conflict("This event is already running")

    config = _normalized_settings(event)
    question_count = int(config.get("question_count") or version.question_count)
    question_count = max(1, min(question_count, version.question_count))
    max_players = min(
        int(config.get("max_players") or event_max_players_for(host)),
        event_max_players_for(host),
    )

    room_request = ArenaRoomCreateRequest(
        quiz_id=quiz.id,
        mode="event",
        question_timer_seconds=int(config["question_timer_seconds"]),
        auto_advance=bool(config["auto_advance"]),
        reveal_pause_seconds=int(config["reveal_pause_seconds"]),
        allow_late_join=bool(config["allow_late_join"]),
        late_join_cutoff_pct=int(config["late_join_cutoff_pct"]),
        time_multiplier_pct=int(config["time_multiplier_pct"]),
    )
    event_config = {
        "title": event.title,
        "total_questions": question_count,
        "max_players": max_players,
        "event_id": str(event.id),
        "event_title": event.title,
        "event_description": event.description,
        "event_category": event.category,
        "event_logo_url": event.logo_url,
        "event_banner_url": event.banner_url,
        "display_mode": event.display_mode,
        "access_mode": event.access_mode,
        "invite_required": bool(event.invite_code),
        "answering_mode": "together",
    }
    room, participant, snapshot = await rooms.create_room(
        session, host, room_request, event_config=event_config
    )

    event.room_id = room.id
    event.version_id = version.id
    event.status = "lobby"
    event.published_at = _utcnow()
    event.updated_at = _utcnow()
    session.add(event)
    await session.flush()

    from app.arena.services.content import add_audit_log

    add_audit_log(
        session,
        actor_user_id=host.id,
        action="event.published",
        target_type="arena_event",
        target_id=str(event.id),
        details={"room_id": str(room.id), "pin": room.pin},
    )
    await session.flush()
    return event, room, participant, _session_response(participant, snapshot)


async def sync_event_status(
    session: AsyncSession,
    event: ArenaEventDefinition,
    room: ArenaRoom,
) -> None:
    """Mirror the room lifecycle onto the event definition."""
    mapping = {
        "lobby": "lobby",
        "live": "live",
        "paused": "paused",
        "ended": "ended",
        "cancelled": "cancelled",
    }
    target = mapping.get(room.status)
    if target and event.status != target:
        event.status = target
        event.updated_at = _utcnow()
        if target == "ended":
            event.ended_at = room.ended_at or _utcnow()
        session.add(event)
        await session.flush()


async def event_for_room(
    session: AsyncSession, room_id: uuid.UUID
) -> Optional[ArenaEventDefinition]:
    result = await session.execute(
        select(ArenaEventDefinition).where(ArenaEventDefinition.room_id == room_id)
    )
    return result.scalars().first()


def _event_xp(standing) -> int:
    base = 50
    correct = int(getattr(standing, "correct_count", 0) or 0)
    rank = int(getattr(standing, "rank", 0) or 0)
    placement_bonus = 100 if rank == 1 else 50 if rank == 2 else 25 if rank == 3 else 0
    return min(500, base + correct * 10 + placement_bonus)


async def claim_result(
    session: AsyncSession,
    user: User,
    event: ArenaEventDefinition,
    participant: ArenaParticipant,
):
    if event.room_id is None or participant.room_id != event.room_id:
        raise _not_found("Event participant not found")
    if participant.role != "player":
        raise _forbidden("Only players can claim event results")

    room = await session.get(ArenaRoom, event.room_id)
    if room is None:
        raise _conflict("Results can be claimed after the event ends")
    await sync_event_status(session, event, room)
    if room.status != "ended":
        raise _conflict("Results can be claimed after the event ends")

    claim = await session.get(ArenaResultClaim, participant.id)
    if claim is not None:
        return claim, await results.room_results(session, room, participant), True

    if participant.user_id is not None and participant.user_id != user.id:
        raise _conflict("These results are already linked to another account")

    existing = (
        await session.execute(
            select(ArenaParticipant).where(
                ArenaParticipant.room_id == room.id,
                ArenaParticipant.user_id == user.id,
            )
        )
    ).scalars().first()
    if existing is not None and existing.id != participant.id:
        raise _conflict("You already participated in this event with another entry")

    result_payload = await results.room_results(session, room, participant)
    standing = next(
        (
            item
            for item in result_payload.standings
            if item.participant_id == participant.id
        ),
        None,
    )
    xp_awarded = _event_xp(standing) if standing is not None else 50

    participant.user_id = user.id
    participant.last_seen_at = _utcnow()
    session.add(participant)

    claim = ArenaResultClaim(
        participant_id=participant.id,
        user_id=user.id,
        xp_awarded=xp_awarded,
    )
    session.add(claim)
    await session.flush()
    return claim, result_payload, False


__all__ = [
    "event_max_players_for",
    "event_question_limit_for",
    "create_event",
    "list_events",
    "get_event",
    "update_event",
    "delete_event",
    "publish_event",
    "sync_event_status",
    "event_for_room",
    "claim_result",
]
