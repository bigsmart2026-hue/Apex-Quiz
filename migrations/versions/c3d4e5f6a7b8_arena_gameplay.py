"""arena gameplay phases and answers

Revision ID: c3d4e5f6a7b8
Revises: b7e2c4a9d1f0
Create Date: 2026-12-04 05:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c3d4e5f6a7b8"
down_revision: Union[str, None] = "b7e2c4a9d1f0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("arena_rooms") as batch_op:
        batch_op.add_column(
            sa.Column(
                "phase",
                sa.String(length=16),
                nullable=False,
                server_default="lobby",
            )
        )
        batch_op.add_column(
            sa.Column("question_started_at", sa.DateTime(), nullable=True)
        )
        batch_op.add_column(
            sa.Column("question_ends_at", sa.DateTime(), nullable=True)
        )
        batch_op.add_column(
            sa.Column("question_revealed_at", sa.DateTime(), nullable=True)
        )
        batch_op.add_column(sa.Column("phase_ends_at", sa.DateTime(), nullable=True))

    op.create_table(
        "arena_answers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("room_id", sa.Uuid(), nullable=False),
        sa.Column("participant_id", sa.Uuid(), nullable=False),
        sa.Column("question_id", sa.Uuid(), nullable=False),
        sa.Column("question_index", sa.Integer(), nullable=False),
        sa.Column("selected_option_id", sa.String(length=64), nullable=False),
        sa.Column("is_correct", sa.Boolean(), nullable=False),
        sa.Column("points", sa.Integer(), nullable=False),
        sa.Column("time_ms", sa.Integer(), nullable=False),
        sa.Column("submitted_at", sa.DateTime(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["participant_id"], ["arena_participants.id"]),
        sa.ForeignKeyConstraint(["question_id"], ["arena_questions.id"]),
        sa.ForeignKeyConstraint(["room_id"], ["arena_rooms.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "room_id",
            "participant_id",
            "question_index",
            name="uq_arena_answers_room_participant_question",
        ),
    )
    op.create_index(
        "ix_arena_answers_room_participant",
        "arena_answers",
        ["room_id", "participant_id"],
        unique=False,
    )
    op.create_index(
        "ix_arena_answers_room_question",
        "arena_answers",
        ["room_id", "question_index"],
        unique=False,
    )
    op.create_index(
        op.f("ix_arena_answers_participant_id"),
        "arena_answers",
        ["participant_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_arena_answers_question_id"),
        "arena_answers",
        ["question_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_arena_answers_room_id"),
        "arena_answers",
        ["room_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_arena_answers_room_id"), table_name="arena_answers")
    op.drop_index(op.f("ix_arena_answers_question_id"), table_name="arena_answers")
    op.drop_index(op.f("ix_arena_answers_participant_id"), table_name="arena_answers")
    op.drop_index("ix_arena_answers_room_question", table_name="arena_answers")
    op.drop_index("ix_arena_answers_room_participant", table_name="arena_answers")
    op.drop_table("arena_answers")

    with op.batch_alter_table("arena_rooms") as batch_op:
        batch_op.drop_column("phase_ends_at")
        batch_op.drop_column("question_revealed_at")
        batch_op.drop_column("question_ends_at")
        batch_op.drop_column("question_started_at")
        batch_op.drop_column("phase")
