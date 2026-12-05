# SPDX-License-Identifier: AGPL-3.0-or-later
"""The similar photos the hint found, not only the first (D-268): the background comparison of
details takes them from there instead of searching again.

Revision ID: 0044
Revises: 0043
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY

revision: str = "0044"
down_revision: str | None = "0043"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("similar_hint", sa.Column("neighbor_ids", ARRAY(sa.Uuid()), nullable=True))


def downgrade() -> None:
    op.drop_column("similar_hint", "neighbor_ids")
