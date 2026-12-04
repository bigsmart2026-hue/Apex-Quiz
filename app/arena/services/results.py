"""Arena final standings and per-question recap."""
import uuid
from collections import defaultdict

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.arena.models import (
    ArenaAnswer,
    ArenaAnswerKey,
    ArenaParticipant,
    ArenaQuestion,
    ArenaQuizVersion,
    ArenaRoom,
)
from app.arena.nicknames import get_naija_nickname
from app.arena.room_schemas import (
    ArenaGameplayOption,
    ArenaResultAnswer,
    ArenaResultQuestion,
    ArenaResultStanding,
    ArenaRoomResultsResponse,
)


def _conflict(message: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=message)


async def room_results(
    session: AsyncSession,
    room: ArenaRoom,
    viewer: ArenaParticipant | None = None,
) -> ArenaRoomResultsResponse:
    if room.status != "ended":
        raise _conflict("Results are available after the room ends")

    version = await session.get(ArenaQuizVersion, room.version_id)
    answers = list(
        (
            await session.execute(
                select(ArenaAnswer).where(ArenaAnswer.room_id == room.id)
            )
        ).scalars().all()
    )
    by_participant: dict[uuid.UUID, list[ArenaAnswer]] = defaultdict(list)
    by_question: dict[uuid.UUID, list[ArenaAnswer]] = defaultdict(list)
    by_index: dict[int, ArenaAnswer] = {}
    for answer in answers:
        by_participant[answer.participant_id].append(answer)
        by_question[answer.question_id].append(answer)
        if viewer is not None and answer.participant_id == viewer.id:
            by_index[answer.question_index] = answer

    players = list(
        (
            await session.execute(
                select(ArenaParticipant)
                .where(
                    ArenaParticipant.room_id == room.id,
                    ArenaParticipant.role == "player",
                )
                .order_by(ArenaParticipant.joined_at)
            )
        ).scalars().all()
    )

    ordered_players = sorted(
        players,
        key=lambda player: (
            -sum(answer.points for answer in by_participant.get(player.id, [])),
            player.joined_at,
        ),
    )
    standings: list[ArenaResultStanding] = []
    for rank, player in enumerate(ordered_players, start=1):
        player_answers = by_participant.get(player.id, [])
        answered_count = len(player_answers)
        correct_count = sum(1 for answer in player_answers if answer.is_correct)
        total_time_ms = sum(answer.time_ms for answer in player_answers)
        accuracy = (correct_count / answered_count * 100) if answered_count else 0
        avg_answer_sec = (
            total_time_ms / answered_count / 1000 if answered_count else 0
        )
        nickname = player.nickname or get_naija_nickname(
            accuracy_pct=accuracy,
            avg_answer_sec=avg_answer_sec,
            rank=rank,
            player_count=len(ordered_players),
        )
        standings.append(
            ArenaResultStanding(
                participant_id=player.id,
                display_name=player.display_name,
                nickname=nickname,
                rank=rank,
                score=sum(answer.points for answer in player_answers),
                answered_count=answered_count,
                correct_count=correct_count,
                total_time_ms=total_time_ms,
            )
        )

    question_rows = (
        await session.execute(
            select(ArenaQuestion, ArenaAnswerKey)
            .join(ArenaAnswerKey, ArenaAnswerKey.question_id == ArenaQuestion.id)
            .where(ArenaQuestion.version_id == room.version_id)
            .order_by(ArenaQuestion.position)
        )
    ).all()
    questions: list[ArenaResultQuestion] = []
    for question, answer_key in question_rows:
        options = [
            ArenaGameplayOption(id=option["id"], text=option["text"])
            for option in (question.options or [])
        ]
        option_text = next(
            (
                option.text
                for option in options
                if option.id.casefold() == answer_key.correct_option_id.casefold()
            ),
            None,
        )
        question_answers = by_question.get(question.id, [])
        questions.append(
            ArenaResultQuestion(
                id=question.id,
                index=question.position - 1,
                number=question.position,
                prompt=question.prompt,
                type=question.type,
                options=options,
                correct_option_id=answer_key.correct_option_id,
                correct_option_text=option_text,
                explanation=question.explanation,
                answered_count=len(question_answers),
                correct_count=sum(
                    1 for answer in question_answers if answer.is_correct
                ),
            )
        )

    my_answers = [
        ArenaResultAnswer(
            question_index=answer.question_index,
            selected_option_id=answer.selected_option_id,
            is_correct=answer.is_correct,
            points=answer.points,
            time_ms=answer.time_ms,
        )
        for answer in sorted(by_index.values(), key=lambda item: item.question_index)
    ]
    my_rank = next(
        (
            standing.rank
            for standing in standings
            if viewer is not None
            and standing.participant_id == viewer.id
        ),
        None,
    )

    return ArenaRoomResultsResponse(
        room_id=room.id,
        pin=room.pin,
        title=room.title,
        status=room.status,  # type: ignore[arg-type]
        version_number=version.version_number if version else 0,
        total_questions=room.total_questions,
        started_at=room.started_at,
        ended_at=room.ended_at,
        standings=standings,
        questions=questions,
        my_answers=my_answers,
        my_rank=my_rank,
    )


__all__ = ["room_results"]
