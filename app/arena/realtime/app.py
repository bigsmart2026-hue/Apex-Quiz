"""Arena realtime WebSocket gateway.

Run with::

    uvicorn app.arena.realtime.app:app --host 0.0.0.0 --port 8001

The gateway keeps WebSocket connections in-process and fans out durable
``arena_events`` rows through short polling. That keeps the REST API and
realtime process deployable as separate services without requiring Redis.
The protocol is versioned (``v: 1``) and additionally runs timer-driven room
advancement for live questions and reveals.
"""
import asyncio
import json
import logging
import uuid
from contextlib import suppress
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, FastAPI, Query, WebSocket, WebSocketDisconnect

from app.arena.models import ArenaParticipant, ArenaRoom
from app.arena.services import gameplay, rooms
from app.arena.services.tokens import decode_ws_ticket
from app.config.settings import get_settings
from app.models.session import async_session_maker


settings = get_settings()
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Apex Arena Realtime",
    version=settings.APP_VERSION,
    docs_url="/docs" if settings.DEBUG else None,
    redoc_url=None,
)
router = APIRouter()


def _utc_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


class ArenaConnectionManager:
    """Track live sockets by room and participant."""

    def __init__(self) -> None:
        self._connections: dict[str, dict[str, WebSocket]] = {}

    async def connect(
        self,
        room_id: uuid.UUID,
        participant_id: uuid.UUID,
        websocket: WebSocket,
    ) -> None:
        await websocket.accept()
        room_key = str(room_id)
        participant_key = str(participant_id)
        room_connections = self._connections.setdefault(room_key, {})
        previous = room_connections.get(participant_key)
        if previous is not None and previous is not websocket:
            with suppress(Exception):
                await previous.close(code=4001, reason="Replaced by a new connection")
        room_connections[participant_key] = websocket

    def disconnect(self, room_id: uuid.UUID, participant_id: uuid.UUID) -> None:
        room_key = str(room_id)
        room_connections = self._connections.get(room_key)
        if not room_connections:
            return
        room_connections.pop(str(participant_id), None)
        if not room_connections:
            self._connections.pop(room_key, None)

    def count(self, room_id: uuid.UUID) -> int:
        return len(self._connections.get(str(room_id), {}))


manager = ArenaConnectionManager()
_room_tick_locks: dict[str, asyncio.Lock] = {}


def _room_tick_lock(room_id: uuid.UUID) -> asyncio.Lock:
    return _room_tick_locks.setdefault(str(room_id), asyncio.Lock())


async def _tick_room(room_id: uuid.UUID) -> None:
    lock = _room_tick_lock(room_id)
    if lock.locked():
        return
    async with lock:
        try:
            async with async_session_maker() as session:
                try:
                    await gameplay.auto_advance_if_due(session, room_id)
                    await session.commit()
                except Exception:
                    await session.rollback()
                    raise
        except Exception:
            logger.exception("Arena auto-advance tick failed")


@app.get("/health")
async def health() -> dict:
    """Liveness and feature-flag state for the realtime process."""
    return {
        "status": "healthy" if settings.ARENA_ENABLED else "disabled",
        "service": "arena-realtime",
        "enabled": settings.ARENA_ENABLED,
        "version": settings.APP_VERSION,
    }


async def _send_json(websocket: WebSocket, message: dict) -> bool:
    try:
        await websocket.send_json(message)
        return True
    except Exception:
        return False


async def _error(websocket: WebSocket, code: str, message: str) -> None:
    await _send_json(
        websocket,
        {"v": 1, "type": "error", "data": {"code": code, "message": message}},
    )


async def _receive_loop(websocket: WebSocket) -> None:
    """Handle client heartbeat and close requests."""
    try:
        while True:
            raw = await websocket.receive_text()
            if len(raw.encode("utf-8")) > settings.ARENA_WS_MAX_MESSAGE_BYTES:
                await _error(websocket, "message_too_large", "Message is too large")
                await websocket.close(code=1009)
                return
            try:
                message = json.loads(raw)
            except json.JSONDecodeError:
                await _error(websocket, "invalid_json", "Message must be valid JSON")
                continue
            if not isinstance(message, dict):
                await _error(websocket, "invalid_message", "Message must be an object")
                continue
            message_type = message.get("type")
            if message_type == "ping":
                await _send_json(
                    websocket,
                    {
                        "v": 1,
                        "type": "pong",
                        "data": {"ts": _utc_timestamp()},
                    },
                )
            elif message_type == "pong":
                continue
            elif message_type == "leave":
                return
            else:
                await _error(
                    websocket,
                    "unsupported_message",
                    "This message type is not supported in the lobby",
                )
    except WebSocketDisconnect:
        return
    except Exception:
        logger.debug("Arena receive loop ended", exc_info=True)


async def _poll_loop(
    websocket: WebSocket,
    room_id: uuid.UUID,
    participant_id: uuid.UUID,
    cursor: int,
) -> None:
    """Poll durable room events and forward them to this participant."""
    while True:
        await asyncio.sleep(1.0)
        await _tick_room(room_id)
        try:
            async with async_session_maker() as session:
                events = await rooms.events_after(session, room_id, cursor)
        except Exception:
            logger.exception("Arena event poll failed")
            await asyncio.sleep(2.0)
            continue

        for event in events:
            cursor = int(event.id or cursor)
            delivered = await _send_json(
                websocket,
                {
                    "v": 1,
                    "type": event.event_type,
                    "event_id": event.id,
                    "data": event.payload,
                },
            )
            if not delivered:
                return

            target_id = str(event.payload.get("participant_id") or "")
            if event.event_type in {"participant.kicked", "participant.left"}:
                if target_id == str(participant_id):
                    with suppress(Exception):
                        await websocket.close(
                            code=4003,
                            reason="Participant session has ended",
                        )
                    return
            if event.event_type in {"room.ended", "room.cancelled"}:
                with suppress(Exception):
                    await websocket.close(
                        code=4000,
                        reason=(
                            "Room ended"
                            if event.event_type == "room.ended"
                            else "Room cancelled"
                        ),
                    )
                return


async def _heartbeat_loop(websocket: WebSocket) -> None:
    """Send periodic server pings so idle proxies keep the socket open."""
    while True:
        await asyncio.sleep(settings.ARENA_WS_HEARTBEAT_SECONDS)
        delivered = await _send_json(
            websocket,
            {"v": 1, "type": "ping", "data": {"ts": _utc_timestamp()}},
        )
        if not delivered:
            return


@router.websocket("/ws/arena")
async def arena_websocket(
    websocket: WebSocket,
    ticket: Optional[str] = Query(default=None),
) -> None:
    """Authenticate a short-lived ticket and stream lobby events."""
    if not settings.ARENA_ENABLED:
        await websocket.close(code=4404, reason="Arena is disabled")
        return
    if not ticket:
        await websocket.close(code=4401, reason="Arena ticket required")
        return

    try:
        payload = decode_ws_ticket(ticket)
        participant_id = uuid.UUID(payload.sub)
        room_id = payload.room_id
    except (ValueError, TypeError):
        await websocket.close(code=4401, reason="Invalid Arena ticket")
        return

    snapshot = None
    cursor = 0
    async with async_session_maker() as session:
        try:
            participant = await session.get(ArenaParticipant, participant_id)
            room = await session.get(ArenaRoom, room_id)
            if (
                participant is None
                or room is None
                or participant.room_id != room_id
                or participant.status in {"kicked", "left"}
                or room.status in {"ended", "cancelled"}
            ):
                await websocket.close(code=4403, reason="Room access denied")
                return

            # Read the cursor before writing presence so no concurrent event
            # can slip between the snapshot and the first poll.
            cursor = await rooms.latest_event_id(session, room_id)
            snapshot = await rooms.mark_connected(session, participant_id)
            if snapshot is None:
                await websocket.close(code=4403, reason="Room access denied")
                return
            await session.commit()
        except Exception:
            await session.rollback()
            logger.exception("Arena WebSocket session setup failed")
            await websocket.close(code=1011, reason="Realtime setup failed")
            return

    await manager.connect(room_id, participant_id, websocket)
    try:
        await _send_json(
            websocket,
            {
                "v": 1,
                "type": "connected",
                "data": {
                    "participant_id": str(participant_id),
                    "room_id": str(room_id),
                    "role": payload.role,
                    "heartbeat_seconds": settings.ARENA_WS_HEARTBEAT_SECONDS,
                },
            },
        )
        await _send_json(
            websocket,
            {
                "v": 1,
                "type": "room.snapshot",
                "data": snapshot.model_dump(mode="json"),
            },
        )

        receive_task = asyncio.create_task(_receive_loop(websocket))
        poll_task = asyncio.create_task(
            _poll_loop(websocket, room_id, participant_id, cursor)
        )
        heartbeat_task = asyncio.create_task(_heartbeat_loop(websocket))
        tasks = {receive_task, poll_task, heartbeat_task}
        try:
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
    except WebSocketDisconnect:
        pass
    except Exception:
        logger.debug("Arena WebSocket ended", exc_info=True)
    finally:
        manager.disconnect(room_id, participant_id)
        async with async_session_maker() as session:
            try:
                await rooms.mark_disconnected(session, participant_id)
                await session.commit()
            except Exception:
                await session.rollback()
                logger.exception("Arena disconnect persistence failed")


app.include_router(router)
