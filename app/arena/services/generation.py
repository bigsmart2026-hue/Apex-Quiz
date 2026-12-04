"""Arena AI generation adapters.

The legacy graph is reused for PDF generation. Topic generation calls Gemini
directly with a synthetic structured-content block. Both paths are normalized
into strict Arena question inputs before persistence.
"""
import json
from typing import Optional

from app.arena.schemas import ArenaDifficulty, ArenaOption, ArenaQuestionInput
from app.config.settings import get_settings
from app.graphs.nodes import _parse_generated_questions, normalize_playable_question
from app.graphs.state import QuizGenerationState
from app.graphs.workflow import quiz_generation_graph
from app.schemas.pdf_structure import StructuredContent
from app.schemas.quiz import DifficultyLevel, GeneratedQuestion, QuestionType
from app.services.gemini_client import gemini_client
from app.services.pdf_processor import PDFProcessor


settings = get_settings()


class ArenaGenerationError(Exception):
    """Raised when an AI generation run cannot produce usable questions."""


def _difficulty_value(value: Optional[str]) -> str:
    return value if value in {"easy", "medium", "hard"} else "medium"


def _question_type_values(values: list[str]) -> list[str]:
    normalized = []
    for value in values:
        if value == "true_false":
            normalized.append("true_false")
        else:
            normalized.append("multiple_choice")
    return normalized or ["multiple_choice"]


def _generated_to_input(question: GeneratedQuestion) -> Optional[ArenaQuestionInput]:
    normalized = normalize_playable_question(question)
    if normalized is None:
        return None

    type_value = getattr(normalized.type, "value", normalized.type)
    correct_answer = str(normalized.correct_answer or "").strip()

    if type_value == "true_false":
        correct_id = "true" if correct_answer.casefold() == "true" else "false"
        options = [
            ArenaOption(id="true", text="True"),
            ArenaOption(id="false", text="False"),
        ]
    else:
        raw_options = [
            str(option).strip()
            for option in (normalized.options or [])
            if str(option).strip()
        ]
        deduped: list[str] = []
        for option in raw_options:
            if option.casefold() not in {existing.casefold() for existing in deduped}:
                deduped.append(option)
        if len(deduped) < 2:
            return None
        if len(deduped) > 4:
            keep = deduped[:4]
            if correct_answer.casefold() not in {option.casefold() for option in keep}:
                keep[-1] = correct_answer
            deduped = keep
        correct_match = next(
            (option for option in deduped if option.casefold() == correct_answer.casefold()),
            None,
        )
        if correct_match is None:
            return None
        option_ids = ["a", "b", "c", "d"]
        options = [
            ArenaOption(id=option_ids[index], text=option)
            for index, option in enumerate(deduped)
        ]
        correct_id = next(
            option.id
            for option in options
            if option.text.casefold() == correct_match.casefold()
        )

    difficulty_value = getattr(normalized.difficulty, "value", normalized.difficulty)
    return ArenaQuestionInput(
        type="true_false" if type_value == "true_false" else "mcq",
        prompt=normalized.question_text,
        options=options,
        correct_option_id=correct_id,
        difficulty=_difficulty_value(difficulty_value),
        topic_tags=[str(tag).strip() for tag in (normalized.topic_tags or []) if str(tag).strip()][:20],
        explanation=normalized.explanation,
        source_reference=normalized.source_reference,
    )


def _convert_questions(questions: list[GeneratedQuestion]) -> list[ArenaQuestionInput]:
    converted = []
    for question in questions:
        item = _generated_to_input(question)
        if item is not None:
            converted.append(item)
    if not converted:
        raise ArenaGenerationError("The AI response did not contain playable questions")
    return converted


async def generate_from_pdf(
    *,
    file_bytes: bytes,
    filename: str,
    question_count: int,
    difficulty: ArenaDifficulty,
    question_types: list[str],
    tier: str,
) -> list[ArenaQuestionInput]:
    try:
        structured = await PDFProcessor().process(file_bytes, filename)
    except Exception as exc:  # pragma: no cover - wraps library-specific failures
        raise ArenaGenerationError(f"Could not read the PDF: {exc}") from exc

    if not isinstance(structured, StructuredContent) or not structured.blocks:
        raise ArenaGenerationError("No usable content was found in the PDF")

    state: QuizGenerationState = {
        "user_id": "",
        "tier": tier,
        "pdf_content": structured,
        "requested_count": question_count,
        "difficulty": DifficultyLevel(_difficulty_value(difficulty)),
        "question_types": [
            QuestionType(value) for value in _question_type_values(question_types)
        ],
        "topics": None,
        "selected_blocks": [],
        "generated_questions": [],
        "validation_errors": [],
        "retry_count": 0,
        "final_questions": [],
        "warnings": [],
        "generation_time_ms": 0,
    }
    final_state = await quiz_generation_graph.ainvoke(state)
    questions = list(final_state.get("final_questions") or [])
    if not questions:
        errors = "; ".join(final_state.get("validation_errors") or [])
        raise ArenaGenerationError(errors or "The PDF did not produce any questions")
    return _convert_questions(questions)[:question_count]


def _parse_topic_questions(response_text: str) -> list[GeneratedQuestion]:
    try:
        start = response_text.find("[")
        end = response_text.rfind("]") + 1
        payload = response_text[start:end] if start >= 0 and end > start else response_text
        data = json.loads(payload)
    except (ValueError, TypeError):
        return []

    questions: list[GeneratedQuestion] = []
    for item in data if isinstance(data, list) else []:
        if not isinstance(item, dict):
            continue
        try:
            questions.append(
                GeneratedQuestion(
                    id=str(item.get("id", "")),
                    type=item.get("type", "multiple_choice"),
                    question_text=item.get("question_text", ""),
                    options=item.get("options"),
                    correct_answer=item.get("correct_answer", ""),
                    explanation=item.get("explanation"),
                    difficulty=item.get("difficulty", "medium"),
                    topic_tags=item.get("topic_tags", []),
                    source_reference=item.get("source_reference"),
                )
            )
        except Exception:
            continue
    return questions


async def generate_from_topic(
    *,
    topic: str,
    subject: Optional[str],
    question_count: int,
    difficulty: ArenaDifficulty,
    question_types: list[str],
) -> list[ArenaQuestionInput]:
    source = (
        f"Topic: {topic}\n"
        f"Subject: {subject or 'general knowledge'}\n"
        "Create accurate, self-contained questions that test understanding of this topic."
    )
    response = await gemini_client.generate_quiz(
        structured_content=source,
        question_count=question_count,
        difficulty=_difficulty_value(difficulty),
        question_types=_question_type_values(question_types),
        topics=[topic],
    )
    if not response.success:
        raise ArenaGenerationError(response.error or "AI generation failed")

    questions = _parse_topic_questions(response.text)
    if not questions:
        # Reuse the legacy parser as a fallback for slightly different shapes.
        questions = _parse_generated_questions(response.text, question_count)
    if not questions:
        raise ArenaGenerationError("The AI response could not be parsed")
    return _convert_questions(questions)[:question_count]
