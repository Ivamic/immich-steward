# SPDX-License-Identifier: AGPL-3.0-or-later
"""The time of a track file can be shifted, as the clock of a camera (D-334).

Revision ID: 0059
Revises: 0058
Create Date: 2026-12-13
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0059"
down_revision: str | None = "0058"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "track_file",
        sa.Column("shift_s", sa.Integer(), nullable=False, server_default=sa.text("0")),
    )


def downgrade() -> None:
    op.drop_column("track_file", "shift_s")
