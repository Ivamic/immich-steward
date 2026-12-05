# SPDX-License-Identifier: AGPL-3.0-or-later
"""The last summary of a worker's cache, shown on the Processing page (D-264).

Revision ID: 0046
Revises: 0045
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0046"
down_revision: str | None = "0045"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("worker", sa.Column("cache", JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("worker", "cache")
