"""Event Arena API schemas.

Event definitions are organizer-facing. Participants never receive an event
definition directly; they interact with the underlying Arena room, whose
snapshot carries the safe event metadata (display mode, title, category).
"""
from datetime import datetime
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.arena.room_schemas import (
    ArenaRoomResultsResponse,
    ArenaRoomSessionResponse,
)


ArenaEventAccessMode = Literal["public", "private"]
ArenaEventDisplayMode = Literal["full", "big_screen"]
ArenaEventAnsweringMode = Literal["together"]
ArenaEventStatus = Literal[
    "draft", "published", "lobby", "live", "paused", "ended", "cancelled"
]
ArenaTimeMultiplier = Literal[0, 25, 50]


class ArenaEventSettings(BaseModel):
    """Competition configuration chosen by the organizer.

    Only existing Apex room knobs are exposed here. Scoring itself remains the
    server-authoritative Apex formula so events never introduce a conflicting
    score calculation.
    """

    question_timer_seconds: int = Field(default=20, ge=5, le=120)
    auto_advance: bool = False
    reveal_pause_seconds: int = Field(default=3, ge=0, le=30)
    allow_late_join: bool = True
    late_join_cutoff_pct: int = Field(default=50, ge=0, le=100)
    time_multiplier_pct: ArenaTimeMultiplier = 0
    question_count: Optional[int] = Field(default=20, ge=1, le=50)
    answering_mode: ArenaEventAnsweringMode = "together"
    max_players: Optional[int] = Field(default=None, ge=1, le=500)


class ArenaEventCreateRequest(BaseModel):
    """Create a draft event from an existing Arena quiz."""

    title: str = Field(..., min_length=1, max_length=120)
    description: Optional[str] = Field(default=None, max_length=2000)
    category: Optional[str] = Field(default=None, max_length=60)
    quiz_id: UUID
    access_mode: ArenaEventAccessMode = "public"
    display_mode: ArenaEventDisplayMode = "full"
    logo_url: Optional[str] = Field(default=None, max_length=500)
    banner_url: Optional[str] = Field(default=None, max_length=500)
    settings: ArenaEventSettings = Field(default_factory=ArenaEventSettings)

    @field_validator("title")
    @classmethod
    def _strip_title(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Title cannot be empty or whitespace")
        return value


class ArenaEventUpdateRequest(BaseModel):
    """Update event metadata, access, display, or competition settings."""

    title: Optional[str] = Field(default=None, min_length=1, max_length=120)
    description: Optional[str] = Field(default=None, max_length=2000)
    category: Optional[str] = Field(default=None, max_length=60)
    quiz_id: Optional[UUID] = None
    access_mode: Optional[ArenaEventAccessMode] = None
    display_mode: Optional[ArenaEventDisplayMode] = None
    logo_url: Optional[str] = Field(default=None, max_length=500)
    banner_url: Optional[str] = Field(default=None, max_length=500)
    settings: Optional[ArenaEventSettings] = None

    @field_validator("title")
    @classmethod
    def _strip_title(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("Title cannot be empty or whitespace")
        return value


class ArenaEventSummary(BaseModel):
    """Event card shown in the host's Event Arena dashboard."""

    id: UUID
    title: str
    description: Optional[str] = None
    category: Optional[str] = None
    status: ArenaEventStatus
    access_mode: ArenaEventAccessMode
    display_mode: ArenaEventDisplayMode
    quiz_id: UUID
    quiz_title: Optional[str] = None
    version_id: Optional[UUID] = None
    question_count: int = 0
    room_id: Optional[UUID] = None
    pin: Optional[str] = None
    join_path: Optional[str] = None
    participant_count: int = 0
    created_at: datetime
    updated_at: datetime
    published_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None


class ArenaEventDetail(ArenaEventSummary):
    """Full organizer view, including configuration and private invite code."""

    logo_url: Optional[str] = None
    banner_url: Optional[str] = None
    settings: ArenaEventSettings
    invite_code: Optional[str] = None
    room_status: Optional[str] = None
    room_phase: Optional[str] = None
    started_at: Optional[datetime] = None


class ArenaEventListResponse(BaseModel):
    """Paginated host event list."""

    items: list[ArenaEventSummary]
    total: int
    limit: int
    offset: int


class ArenaEventPublishResponse(BaseModel):
    """Result of publishing an event into a live lobby room."""

    event: ArenaEventDetail
    session: ArenaRoomSessionResponse


class ArenaEventClaimResponse(BaseModel):
    """Idempotent guest-to-account result claim."""

    claimed: bool
    already_claimed: bool
    xp_awarded: int
    event_title: str
    participant_id: UUID
    results: ArenaRoomResultsResponse


__all__ = [
    "ArenaEventAccessMode",
    "ArenaEventDisplayMode",
    "ArenaEventAnsweringMode",
    "ArenaEventStatus",
    "ArenaTimeMultiplier",
    "ArenaEventSettings",
    "ArenaEventCreateRequest",
    "ArenaEventUpdateRequest",
    "ArenaEventSummary",
    "ArenaEventDetail",
    "ArenaEventListResponse",
    "ArenaEventPublishResponse",
    "ArenaEventClaimResponse",
]
