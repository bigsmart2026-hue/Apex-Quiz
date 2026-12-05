"""Arena API schemas.

Owner-facing schemas may include answer keys for editing. Player and room
payloads will live in a separate module in later milestones and must never
reuse these response models.
"""
from datetime import datetime
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator


ArenaDifficulty = Literal["easy", "medium", "hard"]
ArenaQuestionType = Literal["mcq", "true_false"]


class ArenaHealthResponse(BaseModel):
    """Health probe for the Arena feature flag."""

    status: str
    service: str = "arena-api"
    enabled: bool
    version: str


class ArenaOption(BaseModel):
    """A single answer option."""

    id: str = Field(..., min_length=1, max_length=64)
    text: str = Field(..., min_length=1, max_length=500)

    @field_validator("id", "text")
    @classmethod
    def _strip_non_empty(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Field cannot be empty or whitespace")
        return value


class ArenaQuestionInput(BaseModel):
    """Question payload accepted by the host editor and generator."""

    type: ArenaQuestionType = "mcq"
    prompt: str = Field(..., min_length=1, max_length=5000)
    options: list[ArenaOption] = Field(..., min_length=2, max_length=4)
    correct_option_id: str = Field(..., min_length=1, max_length=64)
    difficulty: Optional[ArenaDifficulty] = None
    topic_tags: list[str] = Field(default_factory=list, max_length=20)
    explanation: Optional[str] = Field(default=None, max_length=3000)
    source_reference: Optional[str] = Field(default=None, max_length=2000)

    @field_validator("prompt")
    @classmethod
    def _strip_prompt(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Prompt cannot be empty or whitespace")
        return value

    @field_validator("topic_tags")
    @classmethod
    def _clean_tags(cls, tags: list[str]) -> list[str]:
        cleaned = [tag.strip() for tag in tags if tag and tag.strip()]
        if len({tag.casefold() for tag in cleaned}) != len(cleaned):
            raise ValueError("Topic tags must be unique")
        return cleaned

    @model_validator(mode="after")
    def _validate_options_and_answer(self) -> "ArenaQuestionInput":
        option_ids = [option.id for option in self.options]
        if len({option_id.casefold() for option_id in option_ids}) != len(option_ids):
            raise ValueError("Option ids must be unique")

        option_texts = [option.text.casefold() for option in self.options]
        if len(set(option_texts)) != len(option_texts):
            raise ValueError("Option text must be unique")

        if self.type == "true_false":
            if len(self.options) != 2:
                raise ValueError("True/false questions must have exactly two options")
            expected = {"true", "false"}
            if {option_id.casefold() for option_id in option_ids} != expected:
                raise ValueError("True/false option ids must be 'true' and 'false'")
        elif len(self.options) < 2:
            raise ValueError("Multiple-choice questions need at least two options")

        if self.correct_option_id.casefold() not in {option_id.casefold() for option_id in option_ids}:
            raise ValueError("correct_option_id must match one of the options")
        return self


class ArenaQuizCreateRequest(BaseModel):
    """Create a blank or manually authored Arena quiz."""

    title: str = Field(..., min_length=1, max_length=120)
    subject: Optional[str] = Field(default=None, max_length=120)
    topic: Optional[str] = Field(default=None, max_length=120)
    difficulty: Optional[ArenaDifficulty] = None
    source_type: Literal["manual", "pdf", "topic"] = "manual"
    source_ref: Optional[str] = Field(default=None, max_length=255)
    questions: list[ArenaQuestionInput] = Field(default_factory=list, max_length=50)

    @field_validator("title")
    @classmethod
    def _strip_title(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Title cannot be empty or whitespace")
        return value


class ArenaQuizUpdateRequest(BaseModel):
    """Update metadata and/or replace the editable draft questions."""

    title: Optional[str] = Field(default=None, min_length=1, max_length=120)
    subject: Optional[str] = Field(default=None, max_length=120)
    topic: Optional[str] = Field(default=None, max_length=120)
    difficulty: Optional[ArenaDifficulty] = None
    questions: Optional[list[ArenaQuestionInput]] = Field(default=None, max_length=50)

    @field_validator("title")
    @classmethod
    def _strip_title(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("Title cannot be empty or whitespace")
        return value


class ArenaTopicGenerationRequest(BaseModel):
    """Queue an AI generation job from a topic prompt."""

    title: Optional[str] = Field(default=None, max_length=120)
    subject: Optional[str] = Field(default=None, max_length=120)
    topic: str = Field(..., min_length=2, max_length=120)
    question_count: int = Field(default=20, ge=1, le=50)
    difficulty: ArenaDifficulty = "medium"
    question_types: list[ArenaQuestionType] = Field(default_factory=lambda: ["mcq"], min_length=1)
    auto_publish: bool = False

    @field_validator("topic")
    @classmethod
    def _strip_topic(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Topic cannot be empty or whitespace")
        return value


class ArenaJobResponse(BaseModel):
    """Generation job status."""

    id: UUID
    type: str
    status: str
    progress: int
    result_quiz_id: Optional[UUID] = None
    error: Optional[str] = None
    attempts: int
    max_attempts: int
    created_at: datetime
    updated_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None


class ArenaVersionSummary(BaseModel):
    """Version metadata without questions."""

    id: UUID
    version_number: int
    status: str
    question_count: int
    created_at: datetime
    published_at: Optional[datetime] = None


class ArenaQuizSummary(BaseModel):
    """Quiz card shown in the host library."""

    id: UUID
    title: str
    subject: Optional[str] = None
    topic: Optional[str] = None
    difficulty: Optional[str] = None
    status: str
    source_type: str
    draft_version_id: Optional[UUID] = None
    current_version_id: Optional[UUID] = None
    draft_question_count: int = 0
    published_question_count: int = 0
    current_version_number: Optional[int] = None
    created_at: datetime
    updated_at: datetime


class ArenaQuizDetail(ArenaQuizSummary):
    """Quiz detail with draft and published version summaries."""

    draft: Optional[ArenaVersionSummary] = None
    current: Optional[ArenaVersionSummary] = None


class ArenaQuizListResponse(BaseModel):
    """Paginated host library."""

    items: list[ArenaQuizSummary]
    total: int
    limit: int
    offset: int


class ArenaQuestionResponse(BaseModel):
    """Owner-only question representation including the answer key."""

    id: UUID
    position: int
    type: str
    prompt: str
    options: list[ArenaOption]
    correct_option_id: str
    difficulty: Optional[str] = None
    topic_tags: list[str] = Field(default_factory=list)
    explanation: Optional[str] = None
    source_reference: Optional[str] = None


class ArenaDraftResponse(BaseModel):
    """Editable draft with answer keys for the owner."""

    quiz_id: UUID
    version_id: UUID
    version_number: int
    status: str
    questions: list[ArenaQuestionResponse]


class ArenaVersionResponse(BaseModel):
    """Published or draft version with owner-visible answer keys."""

    quiz_id: UUID
    version_id: UUID
    version_number: int
    status: str
    question_count: int
    created_at: datetime
    published_at: Optional[datetime] = None
    questions: list[ArenaQuestionResponse]


class ArenaPublishResponse(BaseModel):
    """Result of publishing a draft."""

    quiz_id: UUID
    version_id: UUID
    version_number: int
    question_count: int
    status: str


class ArenaJobCreateResponse(BaseModel):
    """Queued generation job identifier."""

    job_id: UUID
    status: str


__all__ = [
    "ArenaHealthResponse",
    "ArenaOption",
    "ArenaQuestionInput",
    "ArenaQuizCreateRequest",
    "ArenaQuizUpdateRequest",
    "ArenaTopicGenerationRequest",
    "ArenaJobResponse",
    "ArenaVersionSummary",
    "ArenaQuizSummary",
    "ArenaQuizDetail",
    "ArenaQuizListResponse",
    "ArenaQuestionResponse",
    "ArenaDraftResponse",
    "ArenaVersionResponse",
    "ArenaPublishResponse",
    "ArenaJobCreateResponse",
]
