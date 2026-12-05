"""arena event definitions and result claims

Revision ID: e5f6a7b8c9d0
Revises: d4e5f6a7b8c9
Create Date: 2026-12-04 09:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e5f6a7b8c9d0"
down_revision: Union[str, None] = "d4e5f6a7b8c9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("arena_participants") as batch_op:
        batch_op.add_column(sa.Column("guest_id", sa.String(length=64), nullable=True))
        batch_op.create_unique_constraint(
            "uq_arena_participants_room_guest", ["room_id", "guest_id"]
        )

    op.create_table(
        "arena_event_definitions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("host_user_id", sa.Uuid(), nullable=False),
        sa.Column("quiz_id", sa.Uuid(), nullable=False),
        sa.Column("version_id", sa.Uuid(), nullable=True),
        sa.Column("room_id", sa.Uuid(), nullable=True),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("category", sa.String(length=60), nullable=True),
        sa.Column("logo_url", sa.String(length=500), nullable=True),
        sa.Column("banner_url", sa.String(length=500), nullable=True),
        sa.Column("access_mode", sa.String(length=16), nullable=False),
        sa.Column("invite_code", sa.String(length=32), nullable=True),
        sa.Column("display_mode", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("settings", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("published_at", sa.DateTime(), nullable=True),
        sa.Column("ended_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["host_user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["quiz_id"], ["arena_quizzes.id"]),
        sa.ForeignKeyConstraint(["version_id"], ["arena_quiz_versions.id"]),
        sa.ForeignKeyConstraint(["room_id"], ["arena_rooms.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_arena_event_definitions_host_user_id"),
        "arena_event_definitions",
        ["host_user_id"],
        unique=False,
    )
    op.create_index(
        "ix_arena_event_definitions_host_status",
        "arena_event_definitions",
        ["host_user_id", "status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_arena_event_definitions_quiz_id"),
        "arena_event_definitions",
        ["quiz_id"],
        unique=False,
    )
    op.create_index(
        "ix_arena_event_definitions_quiz",
        "arena_event_definitions",
        ["quiz_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_arena_event_definitions_room_id"),
        "arena_event_definitions",
        ["room_id"],
        unique=False,
    )
    op.create_index(
        "ix_arena_event_definitions_room",
        "arena_event_definitions",
        ["room_id"],
        unique=True,
    )
    op.create_index(
        op.f("ix_arena_event_definitions_version_id"),
        "arena_event_definitions",
        ["version_id"],
        unique=False,
    )

    op.create_table(
        "arena_result_claims",
        sa.Column("participant_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("xp_awarded", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["participant_id"], ["arena_participants.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("participant_id"),
        sa.UniqueConstraint(
            "participant_id", name="uq_arena_result_claims_participant"
        ),
    )
    op.create_index(
        op.f("ix_arena_result_claims_user_id"),
        "arena_result_claims",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        "ix_arena_result_claims_user",
        "arena_result_claims",
        ["user_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_arena_result_claims_user", table_name="arena_result_claims")
    op.drop_index(
        op.f("ix_arena_result_claims_user_id"), table_name="arena_result_claims"
    )
    op.drop_table("arena_result_claims")

    op.drop_index(
        op.f("ix_arena_event_definitions_version_id"),
        table_name="arena_event_definitions",
    )
    op.drop_index(
        "ix_arena_event_definitions_room", table_name="arena_event_definitions"
    )
    op.drop_index(
        op.f("ix_arena_event_definitions_room_id"),
        table_name="arena_event_definitions",
    )
    op.drop_index(
        "ix_arena_event_definitions_quiz", table_name="arena_event_definitions"
    )
    op.drop_index(
        op.f("ix_arena_event_definitions_quiz_id"),
        table_name="arena_event_definitions",
    )
    op.drop_index(
        "ix_arena_event_definitions_host_status",
        table_name="arena_event_definitions",
    )
    op.drop_index(
        op.f("ix_arena_event_definitions_host_user_id"),
        table_name="arena_event_definitions",
    )
    op.drop_table("arena_event_definitions")

    with op.batch_alter_table("arena_participants") as batch_op:
        batch_op.drop_constraint(
            "uq_arena_participants_room_guest", type_="unique"
        )
        batch_op.drop_column("guest_id")
