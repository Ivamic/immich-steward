# SPDX-License-Identifier: AGPL-3.0-or-later
"""A track gives a point only to the cameras joined to it on the day: "my own way" goes (D-331).

Revision ID: 0058
Revises: 0057
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0058"
down_revision: str | None = "0057"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_column("track_device", "mine")


def downgrade() -> None:
    op.add_column(
        "track_device",
        sa.Column("mine", sa.Boolean(), nullable=False, server_default=sa.text("true")),
    )
