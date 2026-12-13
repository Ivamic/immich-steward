# SPDX-License-Identifier: AGPL-3.0-or-later
"""The shift of the clock a photo was set on the way of the Day with (D-337).

Revision ID: 0062
Revises: 0061
Create Date: 2026-12-13
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0062"
down_revision: str | None = "0061"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("location_change", sa.Column("clock_shift_s", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("location_change", "clock_shift_s")
