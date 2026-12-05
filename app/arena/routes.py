"""Arena REST API routes.

The health endpoint remains reachable while Arena is disabled. Every content
endpoint is feature-flagged and owner-scoped. Answer keys are returned only by
owner management routes or after a live room question is revealed.
"""
import uuid
from typing import Optional

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.upload_utils import read_upload_limited
from app.arena import event_schemas, room_schemas, schemas
from app.arena.deps import (
    get_arena_participant,
    require_arena_enabled,
    require_arena_host,
)
from app.arena.services import content, events, gameplay, jobs, results, rooms
from app.arena.services.tokens import create_participant_token
from app.auth.dependencies import (
    get_current_user,
    get_current_user_optional,
    require_paid_tier,
)
from app.config.settings import get_settings
from app.models.database import User
from app.models.session import get_db_session
from app.schemas.common import ErrorCode, ErrorDetail, SuccessResponse


settings = get_settings()

router = APIRouter(prefix="/arena/v1", tags=["arena"])
content_router = APIRouter(
    prefix="/arena/v1",
    tags=["arena"],
    dependencies=[Depends(require_arena_enabled)],
)
room_router = APIRouter(
    prefix="/arena/v1",
    tags=["arena"],
    dependencies=[Depends(require_arena_enabled)],
)
event_router = APIRouter(
    prefix="/arena/v1",
    tags=["arena"],
    dependencies=[Depends(require_arena_enabled)],
)


def _validation_error(message: str, field: Optional[str] = None) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail=ErrorDetail(
            code=ErrorCode.VALIDATION_ERROR,
            message=message,
            field=field,
            recoverable=True,
        ).model_dump(),
    )


def _normalize_difficulty(value: Optional[str]) -> str:
    normalized = (value or "medium").strip().lower()
    if normalized not in {"easy", "medium", "hard"}:
        raise _validation_error("difficulty must be easy, medium, or hard", "difficulty")
    return normalized


def _normalize_question_types(value: Optional[str]) -> list[str]:
    if not value:
        return ["mcq"]
    items = [item.strip().lower() for item in value.split(",") if item.strip()]
    if not items:
        return ["mcq"]
    if any(item not in {"mcq", "true_false"} for item in items):
        raise _validation_error(
            "question_types must contain mcq and/or true_false",
            "question_types",
        )
    return list(dict.fromkeys(items))


def _check_question_count(user: User, question_count: int) -> None:
    limit = content.question_limit_for(user)
    if question_count > limit:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=ErrorDetail(
                code=ErrorCode.TIER_LIMIT_EXCEEDED,
                message=f"Your plan allows at most {limit} questions per Arena quiz",
                recoverable=True,
                suggestions=["Upgrade to premium for up to 50 questions"],
            ).model_dump(),
        )


@router.get("/health", response_model=schemas.ArenaHealthResponse)
async def arena_health() -> schemas.ArenaHealthResponse:
    """Report Arena availability without exposing any room data."""
    return schemas.ArenaHealthResponse(
        status="healthy" if settings.ARENA_ENABLED else "disabled",
        enabled=settings.ARENA_ENABLED,
        version=settings.APP_VERSION,
    )


@content_router.post(
    "/quizzes/generate/pdf",
    response_model=SuccessResponse[schemas.ArenaJobCreateResponse],
    status_code=status.HTTP_202_ACCEPTED,
)
async def generate_from_pdf(
    file: UploadFile = File(...),
    question_count: int = Form(default=20, ge=1, le=50),
    difficulty: Optional[str] = Form(default="medium"),
    question_types: Optional[str] = Form(default=None),
    title: Optional[str] = Form(default=None),
    subject: Optional[str] = Form(default=None),
    topic: Optional[str] = Form(default=None),
    auto_publish: bool = Form(default=False),
    user: User = Depends(require_paid_tier),
    session: AsyncSession = Depends(get_db_session),
):
    """Queue PDF-based Arena generation (premium only)."""
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise _validation_error("Upload a PDF file", "file")
    _check_question_count(user, question_count)

    file_bytes = await read_upload_limited(
        file, settings.pdf_max_bytes, field_name="PDF"
    )
    job = await jobs.create_generation_job(
        session,
        owner=user,
        job_type="pdf",
        payload={
            "title": (title or "").strip()[:120] or None,
            "subject": (subject or "").strip()[:120] or None,
            "topic": (topic or "").strip()[:120] or None,
            "question_count": question_count,
            "difficulty": _normalize_difficulty(difficulty),
            "question_types": _normalize_question_types(question_types),
            "auto_publish": auto_publish,
        },
        source_filename=file.filename,
        source_bytes=file_bytes,
    )
    return SuccessResponse(
        data=schemas.ArenaJobCreateResponse(job_id=job.id, status=job.status),
        message="Generation queued",
    )


@content_router.post(
    "/quizzes/generate/topic",
    response_model=SuccessResponse[schemas.ArenaJobCreateResponse],
    status_code=status.HTTP_202_ACCEPTED,
)
async def generate_from_topic(
    request: schemas.ArenaTopicGenerationRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Queue topic-based Arena generation."""
    _check_question_count(user, request.question_count)
    job = await jobs.create_generation_job(
        session,
        owner=user,
        job_type="topic",
        payload={
            "title": request.title,
            "subject": request.subject,
            "topic": request.topic,
            "question_count": request.question_count,
            "difficulty": request.difficulty,
            "question_types": [str(value) for value in request.question_types],
            "auto_publish": request.auto_publish,
        },
    )
    return SuccessResponse(
        data=schemas.ArenaJobCreateResponse(job_id=job.id, status=job.status),
        message="Generation queued",
    )


@content_router.get(
    "/quizzes",
    response_model=SuccessResponse[schemas.ArenaQuizListResponse],
)
async def list_quizzes(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """List the caller's Arena quizzes."""
    if status_filter and status_filter not in {"draft", "published", "archived"}:
        raise _validation_error("status must be draft, published, or archived", "status")
    result = await content.list_quizzes(
        session,
        user.id,
        limit=limit,
        offset=offset,
        status_filter=status_filter,
    )
    return SuccessResponse(data=result)


@content_router.post(
    "/quizzes",
    response_model=SuccessResponse[schemas.ArenaQuizDetail],
    status_code=status.HTTP_201_CREATED,
)
async def create_quiz(
    request: schemas.ArenaQuizCreateRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Create a blank or manually authored Arena quiz."""
    result = await content.create_quiz(session, user, request)
    return SuccessResponse(data=result, message="Arena quiz created")


@content_router.get(
    "/quizzes/{quiz_id}",
    response_model=SuccessResponse[schemas.ArenaQuizDetail],
)
async def get_quiz(
    quiz_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Get a quiz with draft and published version summaries."""
    result = await content.get_quiz_detail(session, quiz_id, user.id)
    return SuccessResponse(data=result)


@content_router.patch(
    "/quizzes/{quiz_id}",
    response_model=SuccessResponse[schemas.ArenaQuizDetail],
)
async def update_quiz(
    quiz_id: uuid.UUID,
    request: schemas.ArenaQuizUpdateRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Update metadata and/or replace the editable draft questions."""
    result = await content.update_quiz(session, user, quiz_id, request)
    return SuccessResponse(data=result, message="Arena quiz updated")


@content_router.delete(
    "/quizzes/{quiz_id}",
    response_model=SuccessResponse[dict],
)
async def delete_quiz(
    quiz_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Delete a draft-only quiz or archive a published quiz."""
    result = await content.delete_quiz(session, user, quiz_id)
    return SuccessResponse(data={"status": result})


@content_router.get(
    "/quizzes/{quiz_id}/draft",
    response_model=SuccessResponse[schemas.ArenaDraftResponse],
)
async def get_draft(
    quiz_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Get the editable draft including answer keys (owner only)."""
    result = await content.get_draft(session, quiz_id, user.id)
    return SuccessResponse(data=result)


@content_router.post(
    "/quizzes/{quiz_id}/publish",
    response_model=SuccessResponse[schemas.ArenaPublishResponse],
)
async def publish_quiz(
    quiz_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Publish the current draft as an immutable version."""
    result = await content.publish_quiz(session, user, quiz_id)
    return SuccessResponse(data=result, message="Arena quiz published")


@content_router.post(
    "/quizzes/{quiz_id}/duplicate",
    response_model=SuccessResponse[schemas.ArenaQuizDetail],
    status_code=status.HTTP_201_CREATED,
)
async def duplicate_quiz(
    quiz_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Duplicate a quiz into a new editable draft."""
    result = await content.duplicate_quiz(session, user, quiz_id)
    return SuccessResponse(data=result, message="Arena quiz duplicated")


@content_router.get(
    "/quizzes/{quiz_id}/versions/{version_id}",
    response_model=SuccessResponse[schemas.ArenaVersionResponse],
)
async def get_version(
    quiz_id: uuid.UUID,
    version_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Get a specific version including answer keys (owner only)."""
    result = await content.get_version(session, quiz_id, version_id, user.id)
    return SuccessResponse(data=result)


@content_router.get(
    "/jobs/{job_id}",
    response_model=SuccessResponse[schemas.ArenaJobResponse],
)
async def get_job(
    job_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Poll an Arena generation job."""
    job = await jobs.get_job(session, job_id, user.id)
    return SuccessResponse(data=jobs.job_response(job))


def _ensure_room_match(participant, room_id: uuid.UUID) -> None:
    if participant.room_id != room_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Arena room not found",
        )


def _session_response(
    room,
    participant,
    snapshot: room_schemas.ArenaRoomResponse,
) -> room_schemas.ArenaRoomSessionResponse:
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
    return room_schemas.ArenaRoomSessionResponse(
        room=snapshot,
        participant=participant_data,
        participant_token=token,
        ws_ticket=rooms.ws_ticket_for(participant).ws_ticket,
    )


@room_router.get(
    "/rooms/hosted",
    response_model=SuccessResponse[room_schemas.ArenaRoomListResponse],
)
async def list_hosted_rooms(
    limit: int = Query(default=20, ge=1, le=100),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """List rooms hosted by the caller, newest first."""
    result = await rooms.hosted_rooms(session, user, limit=limit)
    return SuccessResponse(data=result)


@room_router.get(
    "/rooms/hosted/{room_id}/results",
    response_model=SuccessResponse[room_schemas.ArenaRoomResultsResponse],
)
async def get_hosted_room_results(
    room_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Fetch a finished room's results from the host library."""
    room = await rooms.hosted_room_for(session, user, room_id)
    return SuccessResponse(data=await results.room_results(session, room))


@room_router.post(
    "/rooms/hosted/{room_id}/rematch",
    response_model=SuccessResponse[room_schemas.ArenaRoomSessionResponse],
    status_code=status.HTTP_201_CREATED,
)
async def rematch_hosted_room(
    room_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Create a fresh lobby from a finished room's quiz and settings."""
    room, participant, snapshot = await rooms.rematch_room(session, user, room_id)
    return SuccessResponse(
        data=_session_response(room, participant, snapshot),
        message="Rematch lobby created",
    )


@room_router.post(
    "/rooms",
    response_model=SuccessResponse[room_schemas.ArenaRoomSessionResponse],
    status_code=status.HTTP_201_CREATED,
)
async def create_room(
    request: room_schemas.ArenaRoomCreateRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Create a live room from a published Arena quiz."""
    room, participant, snapshot = await rooms.create_room(session, user, request)
    return SuccessResponse(
        data=_session_response(room, participant, snapshot),
        message="Arena room created",
    )


@room_router.post(
    "/rooms/join",
    response_model=SuccessResponse[room_schemas.ArenaRoomSessionResponse],
)
async def join_room(
    request: room_schemas.ArenaRoomJoinRequest,
    user: Optional[User] = Depends(get_current_user_optional),
    session: AsyncSession = Depends(get_db_session),
):
    """Join a room by PIN as a registered user or guest."""
    room, participant, snapshot = await rooms.join_room(session, user, request)
    return SuccessResponse(
        data=_session_response(room, participant, snapshot),
        message="Joined Arena room",
    )


@room_router.get(
    "/rooms/{room_id}",
    response_model=SuccessResponse[room_schemas.ArenaRoomResponse],
)
async def get_room(
    room_id: uuid.UUID,
    participant=Depends(get_arena_participant),
    session: AsyncSession = Depends(get_db_session),
):
    """Fetch the current room snapshot for a participant."""
    _ensure_room_match(participant, room_id)
    room = await rooms.room_for_participant(session, participant)
    return SuccessResponse(
        data=await rooms.get_room_snapshot(session, room, viewer=participant)
    )


@room_router.get(
    "/rooms/{room_id}/results",
    response_model=SuccessResponse[room_schemas.ArenaRoomResultsResponse],
)
async def get_room_results(
    room_id: uuid.UUID,
    participant=Depends(get_arena_participant),
    session: AsyncSession = Depends(get_db_session),
):
    """Fetch final standings and recap for a finished room."""
    _ensure_room_match(participant, room_id)
    room = await rooms.room_for_participant(session, participant)
    return SuccessResponse(data=await results.room_results(session, room, participant))


@room_router.post(
    "/rooms/{room_id}/ticket",
    response_model=SuccessResponse[room_schemas.ArenaRoomTicketResponse],
)
async def get_room_ticket(
    room_id: uuid.UUID,
    participant=Depends(get_arena_participant),
):
    """Issue a fresh short-lived WebSocket ticket."""
    _ensure_room_match(participant, room_id)
    return SuccessResponse(data=rooms.ws_ticket_for(participant))


@room_router.patch(
    "/rooms/{room_id}/settings",
    response_model=SuccessResponse[room_schemas.ArenaRoomResponse],
)
async def update_room_settings(
    room_id: uuid.UUID,
    request: room_schemas.ArenaRoomSettingsUpdateRequest,
    participant=Depends(require_arena_host),
    session: AsyncSession = Depends(get_db_session),
):
    """Update lobby settings before the host starts the game."""
    _ensure_room_match(participant, room_id)
    snapshot = await rooms.update_room_settings(session, participant, request)
    return SuccessResponse(data=snapshot, message="Room settings updated")


@room_router.post(
    "/rooms/{room_id}/start",
    response_model=SuccessResponse[room_schemas.ArenaRoomResponse],
)
async def start_room(
    room_id: uuid.UUID,
    participant=Depends(require_arena_host),
    session: AsyncSession = Depends(get_db_session),
):
    """Start the lobby and freeze settings."""
    _ensure_room_match(participant, room_id)
    snapshot = await rooms.start_room(session, participant)
    return SuccessResponse(data=snapshot, message="Arena room started")


@room_router.post(
    "/rooms/{room_id}/answers",
    response_model=SuccessResponse[room_schemas.ArenaRoomResponse],
)
async def submit_answer(
    room_id: uuid.UUID,
    request: room_schemas.ArenaAnswerSubmitRequest,
    participant=Depends(get_arena_participant),
    session: AsyncSession = Depends(get_db_session),
):
    """Lock a player's answer for the currently open question."""
    _ensure_room_match(participant, room_id)
    snapshot = await gameplay.submit_answer(session, participant, request)
    return SuccessResponse(data=snapshot, message="Answer locked")


@room_router.post(
    "/rooms/{room_id}/reveal",
    response_model=SuccessResponse[room_schemas.ArenaRoomResponse],
)
async def reveal_question(
    room_id: uuid.UUID,
    participant=Depends(require_arena_host),
    session: AsyncSession = Depends(get_db_session),
):
    """Reveal the correct answer and update the scoreboard."""
    _ensure_room_match(participant, room_id)
    room = await rooms.room_for_participant(session, participant)
    snapshot = await gameplay.reveal_question(session, room)
    return SuccessResponse(data=snapshot, message="Question revealed")


@room_router.post(
    "/rooms/{room_id}/next",
    response_model=SuccessResponse[room_schemas.ArenaRoomResponse],
)
async def next_question(
    room_id: uuid.UUID,
    participant=Depends(require_arena_host),
    session: AsyncSession = Depends(get_db_session),
):
    """Open the next question, or finish the room after the last one."""
    _ensure_room_match(participant, room_id)
    room = await rooms.room_for_participant(session, participant)
    snapshot = await gameplay.advance_question(session, room)
    return SuccessResponse(data=snapshot, message="Advanced to the next question")


@room_router.post(
    "/rooms/{room_id}/pause",
    response_model=SuccessResponse[room_schemas.ArenaRoomResponse],
)
async def pause_room(
    room_id: uuid.UUID,
    participant=Depends(require_arena_host),
    session: AsyncSession = Depends(get_db_session),
):
    """Pause an active question or reveal and freeze its timers."""
    _ensure_room_match(participant, room_id)
    snapshot = await rooms.pause_room(session, participant)
    return SuccessResponse(data=snapshot, message="Arena room paused")


@room_router.post(
    "/rooms/{room_id}/resume",
    response_model=SuccessResponse[room_schemas.ArenaRoomResponse],
)
async def resume_room(
    room_id: uuid.UUID,
    participant=Depends(require_arena_host),
    session: AsyncSession = Depends(get_db_session),
):
    """Resume a paused room without losing remaining question time."""
    _ensure_room_match(participant, room_id)
    snapshot = await rooms.resume_room(session, participant)
    return SuccessResponse(data=snapshot, message="Arena room resumed")


@room_router.post(
    "/rooms/{room_id}/cancel",
    response_model=SuccessResponse[room_schemas.ArenaRoomResponse],
)
async def cancel_room(
    room_id: uuid.UUID,
    participant=Depends(require_arena_host),
    session: AsyncSession = Depends(get_db_session),
):
    """Cancel the room without producing final results."""
    _ensure_room_match(participant, room_id)
    snapshot = await rooms.cancel_room(session, participant)
    return SuccessResponse(data=snapshot, message="Arena room cancelled")


@room_router.post(
    "/rooms/{room_id}/end",
    response_model=SuccessResponse[room_schemas.ArenaRoomResponse],
)
async def end_room(
    room_id: uuid.UUID,
    participant=Depends(require_arena_host),
    session: AsyncSession = Depends(get_db_session),
):
    """End the room for everyone."""
    _ensure_room_match(participant, room_id)
    snapshot = await rooms.end_room(session, participant)
    return SuccessResponse(data=snapshot, message="Arena room ended")


@room_router.post(
    "/rooms/{room_id}/kick/{participant_id}",
    response_model=SuccessResponse[room_schemas.ArenaRoomResponse],
)
async def kick_participant(
    room_id: uuid.UUID,
    participant_id: uuid.UUID,
    participant=Depends(require_arena_host),
    session: AsyncSession = Depends(get_db_session),
):
    """Remove a player or spectator from the room."""
    _ensure_room_match(participant, room_id)
    snapshot = await rooms.kick_participant(session, participant, participant_id)
    return SuccessResponse(data=snapshot, message="Participant removed")


@room_router.post(
    "/rooms/{room_id}/ready",
    response_model=SuccessResponse[room_schemas.ArenaRoomResponse],
)
async def set_ready(
    room_id: uuid.UUID,
    request: room_schemas.ArenaReadyRequest,
    participant=Depends(get_arena_participant),
    session: AsyncSession = Depends(get_db_session),
):
    """Toggle player ready state in the lobby."""
    _ensure_room_match(participant, room_id)
    snapshot = await rooms.set_ready(session, participant, request.ready)
    return SuccessResponse(data=snapshot)


@room_router.post(
    "/rooms/{room_id}/leave",
    response_model=SuccessResponse[dict],
)
async def leave_room(
    room_id: uuid.UUID,
    participant=Depends(get_arena_participant),
    session: AsyncSession = Depends(get_db_session),
):
    """Leave a room. A host leaving ends the room."""
    _ensure_room_match(participant, room_id)
    snapshot = await rooms.leave_room(session, participant)
    return SuccessResponse(
        data={"room_status": snapshot.status},
        message="Left Arena room",
    )


@event_router.get(
    "/events",
    response_model=SuccessResponse[event_schemas.ArenaEventListResponse],
)
async def list_events(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """List the caller's Event Arena definitions."""
    allowed = {"draft", "published", "lobby", "live", "paused", "ended", "cancelled"}
    if status_filter and status_filter not in allowed:
        raise _validation_error(
            "status must be draft, published, lobby, live, paused, ended, or cancelled",
            "status",
        )
    result = await events.list_events(
        session, user, limit=limit, offset=offset, status_filter=status_filter
    )
    return SuccessResponse(data=result)


@event_router.post(
    "/events",
    response_model=SuccessResponse[event_schemas.ArenaEventDetail],
    status_code=status.HTTP_201_CREATED,
)
async def create_event(
    request: event_schemas.ArenaEventCreateRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Create a draft Event Arena definition from an owned quiz."""
    result = await events.create_event(session, user, request)
    return SuccessResponse(data=result, message="Event created")


@event_router.get(
    "/events/{event_id}",
    response_model=SuccessResponse[event_schemas.ArenaEventDetail],
)
async def get_event(
    event_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Get an event definition owned by the caller."""
    result = await events.get_event(session, user, event_id)
    return SuccessResponse(data=result)


@event_router.patch(
    "/events/{event_id}",
    response_model=SuccessResponse[event_schemas.ArenaEventDetail],
)
async def update_event(
    event_id: uuid.UUID,
    request: event_schemas.ArenaEventUpdateRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Update event metadata or competition settings before it starts."""
    result = await events.update_event(session, user, event_id, request)
    return SuccessResponse(data=result, message="Event updated")


@event_router.delete(
    "/events/{event_id}",
    response_model=SuccessResponse[dict],
)
async def delete_event(
    event_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Delete an unpublished event definition."""
    result = await events.delete_event(session, user, event_id)
    return SuccessResponse(data={"status": result}, message="Event deleted")


@event_router.post(
    "/events/{event_id}/publish",
    response_model=SuccessResponse[event_schemas.ArenaEventPublishResponse],
    status_code=status.HTTP_201_CREATED,
)
async def publish_event(
    event_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Publish an event into a lobby room and return the host session."""
    event, _room, _participant, session_data = await events.publish_event(
        session, user, event_id
    )
    detail = await events.get_event(session, user, event.id)
    return SuccessResponse(
        data=event_schemas.ArenaEventPublishResponse(
            event=detail, session=session_data
        ),
        message="Event published",
    )


@event_router.post(
    "/events/{event_id}/claim",
    response_model=SuccessResponse[event_schemas.ArenaEventClaimResponse],
)
async def claim_event_result(
    event_id: uuid.UUID,
    user: User = Depends(get_current_user),
    participant=Depends(get_arena_participant),
    session: AsyncSession = Depends(get_db_session),
):
    """Link a guest event entry to the caller and award XP once."""
    event = await events.event_for_room(session, participant.room_id)
    if event is None or event.id != event_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Event not found for this participant",
        )
    claim, result_payload, already_claimed = await events.claim_result(
        session, user, event, participant
    )
    return SuccessResponse(
        data=event_schemas.ArenaEventClaimResponse(
            claimed=True,
            already_claimed=already_claimed,
            xp_awarded=claim.xp_awarded,
            event_title=event.title,
            participant_id=participant.id,
            results=result_payload,
        ),
        message=(
            "Event result already claimed"
            if already_claimed
            else "Event result claimed"
        ),
    )


__all__ = ["router", "content_router", "room_router", "event_router"]
