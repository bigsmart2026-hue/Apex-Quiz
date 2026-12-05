"""Player- and host-facing Arena room payloads.

Room snapshots may contain the open question and, after reveal, its answer.
They never contain future questions, answer keys before reveal, or another
participant's answer. Broadcast snapshots are safe for every participant.
"""
from datetime import datetime
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


ArenaRoomMode = Literal["live", "event"]
ArenaRoomRole = Literal["host", "player", "spectator"]
ArenaRoomStatus = Literal["lobby", "live", "paused", "ended", "cancelled"]
ArenaRoomPhase = Literal["lobby", "question", "reveal", "ended"]
ArenaTimeMultiplier = Literal[0, 25, 50]
ArenaDisplayMode = Literal["full", "big_screen"]
ArenaAccessMode = Literal["public", "private"]


class ArenaRoomSettingsResponse(BaseModel):
    """Frozen (or lobby-editable) room configuration visible to players."""

    question_timer_seconds: int
    auto_advance: bool
    reveal_pause_seconds: int
    allow_late_join: bool
    late_join_cutoff_pct: int
    time_multiplier_pct: ArenaTimeMultiplier
    max_players: int
    max_spectators: int


class ArenaRoomCreateRequest(BaseModel):
    """Create a live room from one of the host's published quizzes."""

    quiz_id: UUID
    mode: ArenaRoomMode = "live"
    question_timer_seconds: int = Field(default=20, ge=5, le=120)
    auto_advance: bool = False
    reveal_pause_seconds: int = Field(default=3, ge=0, le=30)
    allow_late_join: bool = True
    late_join_cutoff_pct: int = Field(default=50, ge=0, le=100)
    time_multiplier_pct: ArenaTimeMultiplier = 0


class ArenaRoomSettingsUpdateRequest(BaseModel):
    """Host-editable lobby settings."""

    question_timer_seconds: Optional[int] = Field(default=None, ge=5, le=120)
    auto_advance: Optional[bool] = None
    reveal_pause_seconds: Optional[int] = Field(default=None, ge=0, le=30)
    allow_late_join: Optional[bool] = None
    late_join_cutoff_pct: Optional[int] = Field(default=None, ge=0, le=100)
    time_multiplier_pct: Optional[ArenaTimeMultiplier] = None
    lobby_locked: Optional[bool] = None


class ArenaRoomJoinRequest(BaseModel):
    """Join a room by PIN, as a registered user or a guest."""

    pin: str = Field(..., min_length=4, max_length=12)
    display_name: str = Field(..., min_length=2, max_length=24)
    role: Literal["player", "spectator"] = "player"
    guest_id: Optional[str] = Field(default=None, min_length=8, max_length=64)
    invite_code: Optional[str] = Field(default=None, max_length=32)

    @field_validator("pin")
    @classmethod
    def _clean_pin(cls, value: str) -> str:
        value = "".join(ch for ch in value.strip() if ch.isdigit())
        if not value:
            raise ValueError("PIN must contain digits")
        return value

    @field_validator("display_name")
    @classmethod
    def _clean_display_name(cls, value: str) -> str:
        value = " ".join(value.split())
        if not value:
            raise ValueError("Display name cannot be empty")
        if len(value) > 24:
            raise ValueError("Display name must be at most 24 characters")
        return value


class ArenaReadyRequest(BaseModel):
    """Player ready toggle in the lobby."""

    ready: bool = True


class ArenaAnswerSubmitRequest(BaseModel):
    """A player's locked choice for the open question."""

    selected_option_id: str = Field(..., min_length=1, max_length=64)

    @field_validator("selected_option_id")
    @classmethod
    def _strip_option(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Select an answer option")
        return value


class ArenaGameplayOption(BaseModel):
    """A player-safe answer option without correctness metadata."""

    id: str
    text: str


class ArenaGameplayQuestion(BaseModel):
    """The open question shown to everyone in the room."""

    id: UUID
    index: int
    number: int
    total: int
    type: str
    prompt: str
    options: list[ArenaGameplayOption]
    started_at: datetime
    ends_at: datetime


class ArenaGameplayReveal(BaseModel):
    """Answer and explanation shown after the question closes."""

    correct_option_id: str
    correct_option_text: Optional[str] = None
    explanation: Optional[str] = None
    revealed_at: datetime
    next_at: Optional[datetime] = None


class ArenaAnswerState(BaseModel):
    """The caller's answer. Correctness is withheld until reveal."""

    question_index: int
    selected_option_id: str
    is_correct: Optional[bool] = None
    points: Optional[int] = None
    time_ms: int
    submitted_at: datetime


class ArenaParticipantResponse(BaseModel):
    """Public participant state in a room snapshot."""

    id: UUID
    display_name: str
    role: ArenaRoomRole
    status: str
    is_ready: bool
    joined_at: datetime
    score: int = 0


class ArenaRoomHostResponse(BaseModel):
    """Minimal host identity shown in the lobby."""

    id: UUID
    display_name: str


class ArenaRoomEventInfo(BaseModel):
    """Safe event metadata attached to an event-backed room snapshot."""

    event_id: Optional[str] = None
    title: Optional[str] = None
    description: Optional[str] = None
    category: Optional[str] = None
    logo_url: Optional[str] = None
    banner_url: Optional[str] = None
    display_mode: ArenaDisplayMode = "full"
    access_mode: ArenaAccessMode = "public"
    invite_required: bool = False


class ArenaRoomResponse(BaseModel):
    """Realtime-safe room snapshot. Never includes questions or answer keys."""

    id: UUID
    pin: str
    status: ArenaRoomStatus
    phase: ArenaRoomPhase
    mode: ArenaRoomMode
    title: str
    quiz_id: UUID
    version_id: UUID
    version_number: int
    total_questions: int
    current_question_index: int
    lobby_locked: bool
    settings: ArenaRoomSettingsResponse
    host: ArenaRoomHostResponse
    event: Optional[ArenaRoomEventInfo] = None
    participants: list[ArenaParticipantResponse]
    question: Optional[ArenaGameplayQuestion] = None
    reveal: Optional[ArenaGameplayReveal] = None
    my_answer: Optional[ArenaAnswerState] = None
    answered_count: int = 0
    server_time: datetime
    phase_ends_at: Optional[datetime] = None
    created_at: datetime
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None


class ArenaRoomSessionResponse(BaseModel):
    """Session credentials returned after creating or joining a room."""

    room: ArenaRoomResponse
    participant: ArenaParticipantResponse
    participant_token: str
    ws_ticket: str
    ws_path: str = "/ws/arena"


class ArenaRoomTicketResponse(BaseModel):
    """Short-lived ticket for a WebSocket connection."""

    ws_ticket: str
    expires_in_seconds: int
    ws_path: str = "/ws/arena"


class ArenaResultStanding(BaseModel):
    """A player's final placement and aggregate performance."""

    participant_id: UUID
    display_name: str
    nickname: Optional[str] = None
    rank: int
    score: int
    answered_count: int
    correct_count: int
    total_time_ms: int


class ArenaResultQuestion(BaseModel):
    """A completed question in the room recap."""

    id: UUID
    index: int
    number: int
    prompt: str
    type: str
    options: list[ArenaGameplayOption]
    correct_option_id: str
    correct_option_text: Optional[str] = None
    explanation: Optional[str] = None
    answered_count: int
    correct_count: int


class ArenaResultAnswer(BaseModel):
    """The caller's answer in a completed room."""

    question_index: int
    selected_option_id: str
    is_correct: bool
    points: int
    time_ms: int


class ArenaRoomResultsResponse(BaseModel):
    """Final room standings and per-question recap."""

    room_id: UUID
    pin: str
    title: str
    status: ArenaRoomStatus
    version_number: int
    total_questions: int
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None
    standings: list[ArenaResultStanding]
    questions: list[ArenaResultQuestion]
    my_answers: list[ArenaResultAnswer] = Field(default_factory=list)
    my_rank: Optional[int] = None


class ArenaRoomSummary(BaseModel):
    """Host dashboard card for an active or recent room."""

    id: UUID
    pin: str
    status: ArenaRoomStatus
    mode: ArenaRoomMode
    title: str
    total_questions: int
    players_count: int
    spectators_count: int
    created_at: datetime
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None


class ArenaRoomListResponse(BaseModel):
    """Hosted room list."""

    items: list[ArenaRoomSummary]
    total: int


__all__ = [
    "ArenaRoomMode",
    "ArenaRoomRole",
    "ArenaRoomStatus",
    "ArenaRoomPhase",
    "ArenaTimeMultiplier",
    "ArenaDisplayMode",
    "ArenaAccessMode",
    "ArenaRoomSettingsResponse",
    "ArenaRoomCreateRequest",
    "ArenaRoomSettingsUpdateRequest",
    "ArenaRoomJoinRequest",
    "ArenaReadyRequest",
    "ArenaAnswerSubmitRequest",
    "ArenaGameplayOption",
    "ArenaGameplayQuestion",
    "ArenaGameplayReveal",
    "ArenaAnswerState",
    "ArenaParticipantResponse",
    "ArenaRoomHostResponse",
    "ArenaRoomEventInfo",
    "ArenaRoomResponse",
    "ArenaRoomSessionResponse",
    "ArenaRoomTicketResponse",
    "ArenaResultStanding",
    "ArenaResultQuestion",
    "ArenaResultAnswer",
    "ArenaRoomResultsResponse",
    "ArenaRoomSummary",
    "ArenaRoomListResponse",
]
