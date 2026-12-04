"""arena rooms, participants, and events

Revision ID: b7e2c4a9d1f0
Revises: 47aec09a18b6
Create Date: 2026-12-04 03:10:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "b7e2c4a9d1f0"
down_revision: Union[str, None] = "47aec09a18b6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "arena_rooms",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("quiz_id", sa.Uuid(), nullable=False),
        sa.Column("version_id", sa.Uuid(), nullable=False),
        sa.Column("host_user_id", sa.Uuid(), nullable=False),
        sa.Column("pin", sa.String(length=12), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("mode", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("settings", sa.JSON(), nullable=False),
        sa.Column("lobby_locked", sa.Boolean(), nullable=False),
        sa.Column("current_question_index", sa.Integer(), nullable=False),
        sa.Column("total_questions", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("started_at", sa.DateTime(), nullable=True),
        sa.Column("ended_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["host_user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["quiz_id"], ["arena_quizzes.id"]),
        sa.ForeignKeyConstraint(["version_id"], ["arena_quiz_versions.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_arena_rooms_host_user_id"), "arena_rooms", ["host_user_id"], unique=False
    )
    op.create_index("ix_arena_rooms_host_status", "arena_rooms", ["host_user_id", "status"], unique=False)
    op.create_index(op.f("ix_arena_rooms_pin"), "arena_rooms", ["pin"], unique=True)
    op.create_index("ix_arena_rooms_quiz", "arena_rooms", ["quiz_id"], unique=False)
    op.create_index(op.f("ix_arena_rooms_quiz_id"), "arena_rooms", ["quiz_id"], unique=False)
    op.create_index("ix_arena_rooms_status_created", "arena_rooms", ["status", "created_at"], unique=False)
    op.create_index(op.f("ix_arena_rooms_version_id"), "arena_rooms", ["version_id"], unique=False)

    op.create_table(
        "arena_participants",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("room_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("display_name", sa.String(length=32), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("is_ready", sa.Boolean(), nullable=False),
        sa.Column("score", sa.Integer(), nullable=False),
        sa.Column("joined_at", sa.DateTime(), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(), nullable=False),
        sa.Column("disconnected_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["room_id"], ["arena_rooms.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("room_id", "user_id", name="uq_arena_participants_room_user"),
    )
    op.create_index(
        op.f("ix_arena_participants_room_id"),
        "arena_participants",
        ["room_id"],
        unique=False,
    )
    op.create_index(
        "ix_arena_participants_room_joined",
        "arena_participants",
        ["room_id", "joined_at"],
        unique=False,
    )
    op.create_index(
        "ix_arena_participants_room_role_status",
        "arena_participants",
        ["room_id", "role", "status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_arena_participants_user_id"),
        "arena_participants",
        ["user_id"],
        unique=False,
    )

    op.create_table(
        "arena_events",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("room_id", sa.Uuid(), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["room_id"], ["arena_rooms.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_arena_events_room_id"), "arena_events", ["room_id"], unique=False)
    op.create_index("ix_arena_events_room_id_id", "arena_events", ["room_id", "id"], unique=False)
    op.create_index("ix_arena_events_type_created", "arena_events", ["event_type", "created_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_arena_events_type_created", table_name="arena_events")
    op.drop_index("ix_arena_events_room_id_id", table_name="arena_events")
    op.drop_index(op.f("ix_arena_events_room_id"), table_name="arena_events")
    op.drop_table("arena_events")

    op.drop_index(op.f("ix_arena_participants_user_id"), table_name="arena_participants")
    op.drop_index("ix_arena_participants_room_role_status", table_name="arena_participants")
    op.drop_index("ix_arena_participants_room_joined", table_name="arena_participants")
    op.drop_index(op.f("ix_arena_participants_room_id"), table_name="arena_participants")
    op.drop_table("arena_participants")

    op.drop_index(op.f("ix_arena_rooms_version_id"), table_name="arena_rooms")
    op.drop_index("ix_arena_rooms_status_created", table_name="arena_rooms")
    op.drop_index(op.f("ix_arena_rooms_quiz_id"), table_name="arena_rooms")
    op.drop_index("ix_arena_rooms_quiz", table_name="arena_rooms")
    op.drop_index(op.f("ix_arena_rooms_pin"), table_name="arena_rooms")
    op.drop_index("ix_arena_rooms_host_status", table_name="arena_rooms")
    op.drop_index(op.f("ix_arena_rooms_host_user_id"), table_name="arena_rooms")
    op.drop_table("arena_rooms")
