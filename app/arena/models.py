"""Arena table models.

These tables are intentionally separate from the legacy ``quizzes`` tables so
single-player quiz generation keeps working untouched. They are added in
milestone M1 and are imported into ``SQLModel.metadata`` automatically.
"""
import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Index,
    Integer,
    JSON,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
)
from sqlmodel import Field, SQLModel


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ArenaQuiz(SQLModel, table=True):
    """A host-owned Arena quiz shell."""

    __tablename__ = "arena_quizzes"
    __table_args__ = (
        Index("ix_arena_quizzes_owner_updated", "owner_id", "updated_at"),
        Index("ix_arena_quizzes_status", "status"),
        Index("ix_arena_quizzes_current_version", "current_version_id"),
        Index("ix_arena_quizzes_draft_version", "draft_version_id"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    owner_id: uuid.UUID = Field(foreign_key="users.id", index=True)
    title: str = Field(sa_column=Column(String(120), nullable=False))
    subject: Optional[str] = Field(default=None, sa_column=Column(String(120)))
    topic: Optional[str] = Field(default=None, sa_column=Column(String(120)))
    difficulty: Optional[str] = Field(default=None, sa_column=Column(String(16)))
    source_type: str = Field(default="manual", sa_column=Column(String(16), nullable=False))
    source_ref: Optional[str] = Field(default=None, sa_column=Column(String(255)))
    status: str = Field(default="draft", sa_column=Column(String(16), nullable=False))
    current_version_id: Optional[uuid.UUID] = Field(default=None)
    draft_version_id: Optional[uuid.UUID] = Field(default=None)
    created_at: datetime = Field(default_factory=_utcnow, sa_column=Column(DateTime, nullable=False))
    updated_at: datetime = Field(default_factory=_utcnow, sa_column=Column(DateTime, nullable=False))


class ArenaQuizVersion(SQLModel, table=True):
    """Immutable published snapshot or the single editable draft of a quiz."""

    __tablename__ = "arena_quiz_versions"
    __table_args__ = (
        UniqueConstraint("quiz_id", "version_number", name="uq_arena_quiz_versions_number"),
        Index("ix_arena_quiz_versions_quiz_status", "quiz_id", "status"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    quiz_id: uuid.UUID = Field(foreign_key="arena_quizzes.id", index=True)
    version_number: int = Field(sa_column=Column(Integer, nullable=False))
    status: str = Field(default="draft", sa_column=Column(String(16), nullable=False))
    question_count: int = Field(default=0, sa_column=Column(Integer, nullable=False, default=0))
    content_hash: Optional[str] = Field(default=None, sa_column=Column(String(64)))
    created_by: uuid.UUID = Field(foreign_key="users.id", index=True)
    created_at: datetime = Field(default_factory=_utcnow, sa_column=Column(DateTime, nullable=False))
    published_at: Optional[datetime] = Field(default=None, sa_column=Column(DateTime))


class ArenaQuestion(SQLModel, table=True):
    """A single immutable question belonging to a quiz version."""

    __tablename__ = "arena_questions"
    __table_args__ = (
        UniqueConstraint("version_id", "position", name="uq_arena_questions_position"),
        Index("ix_arena_questions_version_position", "version_id", "position"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    version_id: uuid.UUID = Field(foreign_key="arena_quiz_versions.id", index=True)
    position: int = Field(sa_column=Column(Integer, nullable=False))
    type: str = Field(default="mcq", sa_column=Column(String(16), nullable=False))
    prompt: str = Field(sa_column=Column(Text, nullable=False))
    options: list[dict] = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    difficulty: Optional[str] = Field(default=None, sa_column=Column(String(16)))
    topic_tags: list[str] = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    explanation: Optional[str] = Field(default=None, sa_column=Column(Text))
    source_reference: Optional[str] = Field(default=None, sa_column=Column(String(255)))
    created_at: datetime = Field(default_factory=_utcnow, sa_column=Column(DateTime, nullable=False))


class ArenaAnswerKey(SQLModel, table=True):
    """Correct answer for a question. Never exposed to players."""

    __tablename__ = "arena_answer_keys"

    question_id: uuid.UUID = Field(foreign_key="arena_questions.id", primary_key=True)
    correct_option_id: str = Field(sa_column=Column(String(64), nullable=False))
    created_at: datetime = Field(default_factory=_utcnow, sa_column=Column(DateTime, nullable=False))


class ArenaGenerationJob(SQLModel, table=True):
    """Durable AI content-generation job."""

    __tablename__ = "arena_generation_jobs"
    __table_args__ = (
        Index("ix_arena_generation_jobs_status_run_at", "status", "run_at"),
        Index("ix_arena_generation_jobs_owner_created", "owner_id", "created_at"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    owner_id: uuid.UUID = Field(foreign_key="users.id", index=True)
    type: str = Field(sa_column=Column(String(16), nullable=False))
    status: str = Field(default="queued", sa_column=Column(String(16), nullable=False))
    progress: int = Field(default=0, sa_column=Column(Integer, nullable=False, default=0))
    payload: dict = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    source_filename: Optional[str] = Field(default=None, sa_column=Column(String(255)))
    source_bytes: Optional[bytes] = Field(default=None, sa_column=Column(LargeBinary))
    result_quiz_id: Optional[uuid.UUID] = Field(default=None, index=True)
    error: Optional[str] = Field(default=None, sa_column=Column(Text))
    attempts: int = Field(default=0, sa_column=Column(Integer, nullable=False, default=0))
    max_attempts: int = Field(default=3, sa_column=Column(Integer, nullable=False, default=3))
    run_at: datetime = Field(default_factory=_utcnow, sa_column=Column(DateTime, nullable=False))
    started_at: Optional[datetime] = Field(default=None, sa_column=Column(DateTime))
    completed_at: Optional[datetime] = Field(default=None, sa_column=Column(DateTime))
    created_at: datetime = Field(default_factory=_utcnow, sa_column=Column(DateTime, nullable=False))
    updated_at: datetime = Field(default_factory=_utcnow, sa_column=Column(DateTime, nullable=False))


class ArenaUsage(SQLModel, table=True):
    """Per-user monthly Arena AI generation usage."""

    __tablename__ = "arena_usage"
    __table_args__ = (
        UniqueConstraint("user_id", "period", name="uq_arena_usage_user_period"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: uuid.UUID = Field(foreign_key="users.id", index=True)
    period: str = Field(sa_column=Column(String(7), nullable=False))
    generations_used: int = Field(default=0, sa_column=Column(Integer, nullable=False, default=0))
    questions_generated: int = Field(default=0, sa_column=Column(Integer, nullable=False, default=0))
    created_at: datetime = Field(default_factory=_utcnow, sa_column=Column(DateTime, nullable=False))
    updated_at: datetime = Field(default_factory=_utcnow, sa_column=Column(DateTime, nullable=False))


class ArenaRoom(SQLModel, table=True):
    """A live Arena room backed by an immutable published quiz version."""

    __tablename__ = "arena_rooms"
    __table_args__ = (
        Index("ix_arena_rooms_host_status", "host_user_id", "status"),
        Index("ix_arena_rooms_status_created", "status", "created_at"),
        Index("ix_arena_rooms_quiz", "quiz_id"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    quiz_id: uuid.UUID = Field(foreign_key="arena_quizzes.id", index=True)
    version_id: uuid.UUID = Field(foreign_key="arena_quiz_versions.id", index=True)
    host_user_id: uuid.UUID = Field(foreign_key="users.id", index=True)
    pin: str = Field(
        sa_column=Column(String(12), unique=True, nullable=False, index=True)
    )
    title: str = Field(sa_column=Column(String(120), nullable=False))
    mode: str = Field(default="live", sa_column=Column(String(16), nullable=False))
    status: str = Field(default="lobby", sa_column=Column(String(16), nullable=False))
    phase: str = Field(
        default="lobby",
        sa_column=Column(String(16), nullable=False, default="lobby"),
    )
    settings: dict = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    lobby_locked: bool = Field(
        default=False, sa_column=Column(Boolean, nullable=False, default=False)
    )
    current_question_index: int = Field(
        default=0, sa_column=Column(Integer, nullable=False, default=0)
    )
    total_questions: int = Field(
        default=0, sa_column=Column(Integer, nullable=False, default=0)
    )
    created_at: datetime = Field(
        default_factory=_utcnow, sa_column=Column(DateTime, nullable=False)
    )
    updated_at: datetime = Field(
        default_factory=_utcnow, sa_column=Column(DateTime, nullable=False)
    )
    started_at: Optional[datetime] = Field(default=None, sa_column=Column(DateTime))
    ended_at: Optional[datetime] = Field(default=None, sa_column=Column(DateTime))
    question_started_at: Optional[datetime] = Field(
        default=None, sa_column=Column(DateTime)
    )
    question_ends_at: Optional[datetime] = Field(
        default=None, sa_column=Column(DateTime)
    )
    question_revealed_at: Optional[datetime] = Field(
        default=None, sa_column=Column(DateTime)
    )
    phase_ends_at: Optional[datetime] = Field(
        default=None, sa_column=Column(DateTime)
    )


class ArenaParticipant(SQLModel, table=True):
    """Host, player, or spectator presence in a single Arena room."""

    __tablename__ = "arena_participants"
    __table_args__ = (
        UniqueConstraint("room_id", "user_id", name="uq_arena_participants_room_user"),
        UniqueConstraint("room_id", "guest_id", name="uq_arena_participants_room_guest"),
        Index(
            "ix_arena_participants_room_role_status",
            "room_id",
            "role",
            "status",
        ),
        Index("ix_arena_participants_room_joined", "room_id", "joined_at"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    room_id: uuid.UUID = Field(foreign_key="arena_rooms.id", index=True)
    user_id: Optional[uuid.UUID] = Field(
        default=None, foreign_key="users.id", index=True
    )
    guest_id: Optional[str] = Field(default=None, sa_column=Column(String(64)))
    display_name: str = Field(sa_column=Column(String(32), nullable=False))
    nickname: Optional[str] = Field(default=None, sa_column=Column(String(32)))
    role: str = Field(default="player", sa_column=Column(String(16), nullable=False))
    status: str = Field(
        default="connected", sa_column=Column(String(16), nullable=False)
    )
    is_ready: bool = Field(
        default=False, sa_column=Column(Boolean, nullable=False, default=False)
    )
    score: int = Field(default=0, sa_column=Column(Integer, nullable=False, default=0))
    joined_at: datetime = Field(
        default_factory=_utcnow, sa_column=Column(DateTime, nullable=False)
    )
    last_seen_at: datetime = Field(
        default_factory=_utcnow, sa_column=Column(DateTime, nullable=False)
    )
    disconnected_at: Optional[datetime] = Field(
        default=None, sa_column=Column(DateTime)
    )


class ArenaAnswer(SQLModel, table=True):
    """A player's locked answer for one question in a live room."""

    __tablename__ = "arena_answers"
    __table_args__ = (
        UniqueConstraint(
            "room_id", "participant_id", "question_index",
            name="uq_arena_answers_room_participant_question",
        ),
        Index("ix_arena_answers_room_question", "room_id", "question_index"),
        Index("ix_arena_answers_room_participant", "room_id", "participant_id"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    room_id: uuid.UUID = Field(foreign_key="arena_rooms.id", index=True)
    participant_id: uuid.UUID = Field(foreign_key="arena_participants.id", index=True)
    question_id: uuid.UUID = Field(foreign_key="arena_questions.id", index=True)
    question_index: int = Field(sa_column=Column(Integer, nullable=False))
    selected_option_id: str = Field(sa_column=Column(String(64), nullable=False))
    is_correct: bool = Field(
        default=False, sa_column=Column(Boolean, nullable=False, default=False)
    )
    points: int = Field(
        default=0, sa_column=Column(Integer, nullable=False, default=0)
    )
    time_ms: int = Field(
        default=0, sa_column=Column(Integer, nullable=False, default=0)
    )
    submitted_at: datetime = Field(
        default_factory=_utcnow, sa_column=Column(DateTime, nullable=False)
    )
    created_at: datetime = Field(
        default_factory=_utcnow, sa_column=Column(DateTime, nullable=False)
    )


class ArenaEvent(SQLModel, table=True):
    """Append-only room event used for realtime fan-out and audit replay."""

    __tablename__ = "arena_events"
    __table_args__ = (
        Index("ix_arena_events_room_id_id", "room_id", "id"),
        Index("ix_arena_events_type_created", "event_type", "created_at"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    room_id: uuid.UUID = Field(foreign_key="arena_rooms.id", index=True)
    event_type: str = Field(sa_column=Column(String(64), nullable=False))
    payload: dict = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    created_at: datetime = Field(
        default_factory=_utcnow, sa_column=Column(DateTime, nullable=False)
    )


class ArenaAuditLog(SQLModel, table=True):
    """Append-only Arena management audit trail."""

    __tablename__ = "arena_audit_logs"
    __table_args__ = (
        Index("ix_arena_audit_logs_actor_created", "actor_user_id", "created_at"),
        Index("ix_arena_audit_logs_action_created", "action", "created_at"),
        Index("ix_arena_audit_logs_target", "target_type", "target_id"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    actor_user_id: Optional[uuid.UUID] = Field(default=None, foreign_key="users.id", index=True)
    action: str = Field(sa_column=Column(String(64), nullable=False))
    target_type: str = Field(sa_column=Column(String(32), nullable=False))
    target_id: Optional[str] = Field(default=None, sa_column=Column(String(64)))
    details: dict = Field(default_factory=dict, sa_column=Column("metadata", JSON, nullable=False))
    created_at: datetime = Field(default_factory=_utcnow, sa_column=Column(DateTime, nullable=False))


class ArenaEventDefinition(SQLModel, table=True):
    """A host-organized Event Arena competition built on an Arena room.

    This is deliberately separate from :class:`ArenaEvent`, which is the
    append-only realtime room event log. An event definition stores the
    organizer-facing metadata and configuration; publishing it creates a
    regular :class:`ArenaRoom` so the existing competition engine is reused.
    """

    __tablename__ = "arena_event_definitions"
    __table_args__ = (
        Index("ix_arena_event_definitions_host_status", "host_user_id", "status"),
        Index("ix_arena_event_definitions_quiz", "quiz_id"),
        Index("ix_arena_event_definitions_room", "room_id", unique=True),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    host_user_id: uuid.UUID = Field(foreign_key="users.id", index=True)
    quiz_id: uuid.UUID = Field(foreign_key="arena_quizzes.id", index=True)
    version_id: Optional[uuid.UUID] = Field(
        default=None, foreign_key="arena_quiz_versions.id", index=True
    )
    room_id: Optional[uuid.UUID] = Field(
        default=None, foreign_key="arena_rooms.id", index=True
    )
    title: str = Field(sa_column=Column(String(120), nullable=False))
    description: Optional[str] = Field(default=None, sa_column=Column(Text))
    category: Optional[str] = Field(default=None, sa_column=Column(String(60)))
    logo_url: Optional[str] = Field(default=None, sa_column=Column(String(500)))
    banner_url: Optional[str] = Field(default=None, sa_column=Column(String(500)))
    access_mode: str = Field(
        default="public", sa_column=Column(String(16), nullable=False, default="public")
    )
    invite_code: Optional[str] = Field(default=None, sa_column=Column(String(32)))
    display_mode: str = Field(
        default="full", sa_column=Column(String(16), nullable=False, default="full")
    )
    status: str = Field(
        default="draft", sa_column=Column(String(16), nullable=False, default="draft")
    )
    settings: dict = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    created_at: datetime = Field(
        default_factory=_utcnow, sa_column=Column(DateTime, nullable=False)
    )
    updated_at: datetime = Field(
        default_factory=_utcnow, sa_column=Column(DateTime, nullable=False)
    )
    published_at: Optional[datetime] = Field(default=None, sa_column=Column(DateTime))
    ended_at: Optional[datetime] = Field(default=None, sa_column=Column(DateTime))


class ArenaResultClaim(SQLModel, table=True):
    """Idempotent link between a guest event participant and an Apex account."""

    __tablename__ = "arena_result_claims"
    __table_args__ = (
        UniqueConstraint("participant_id", name="uq_arena_result_claims_participant"),
        Index("ix_arena_result_claims_user", "user_id"),
    )

    participant_id: uuid.UUID = Field(
        foreign_key="arena_participants.id", primary_key=True
    )
    user_id: uuid.UUID = Field(foreign_key="users.id", index=True)
    xp_awarded: int = Field(
        default=0, sa_column=Column(Integer, nullable=False, default=0)
    )
    created_at: datetime = Field(
        default_factory=_utcnow, sa_column=Column(DateTime, nullable=False)
    )


__all__ = [
    "ArenaQuiz",
    "ArenaQuizVersion",
    "ArenaQuestion",
    "ArenaAnswerKey",
    "ArenaGenerationJob",
    "ArenaUsage",
    "ArenaRoom",
    "ArenaParticipant",
    "ArenaAnswer",
    "ArenaEvent",
    "ArenaAuditLog",
    "ArenaEventDefinition",
    "ArenaResultClaim",
]
