"""arena foundation

Revision ID: af355ba3c209
Revises: fd8c63641ca1
Create Date: 2026-12-04 00:37:59.642467

"""
from typing import Sequence, Union


# revision identifiers, used by Alembic.
revision: str = 'af355ba3c209'
down_revision: Union[str, None] = 'fd8c63641ca1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Intentionally empty: establishes the Arena migration branch after the
    # legacy schema baseline. Arena tables are added in M1.
    pass


def downgrade() -> None:
    pass
