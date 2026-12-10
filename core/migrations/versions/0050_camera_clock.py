# SPDX-License-Identifier: AGPL-3.0-or-later
"""How far off the clock of a camera is, over a period (D-319): for the Day on the map.

Revision ID: 0050
Revises: 0049
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision: str = "0050"
down_revision: str | None = "0049"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "camera_clock",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "account_id",
            UUID(as_uuid=True),
            sa.ForeignKey("account.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "owner_id",
            UUID(as_uuid=True),
            sa.ForeignKey("account.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("camera", sa.String(512), nullable=False),
        sa.Column("valid_from", sa.DateTime(timezone=False), nullable=True),
        sa.Column("valid_to", sa.DateTime(timezone=False), nullable=True),
        sa.Column("shift_s", sa.Integer(), nullable=False),
        sa.Column("drift_s_per_day", sa.Float(), nullable=False, server_default="0"),
        sa.Column("relative_to", sa.String(512), nullable=True),
        sa.Column("source", sa.String(16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_camera_clock_account_id", "camera_clock", ["account_id"])
    op.create_index("ix_camera_clock_owner_id", "camera_clock", ["owner_id"])


def downgrade() -> None:
    op.drop_index("ix_camera_clock_owner_id", table_name="camera_clock")
    op.drop_index("ix_camera_clock_account_id", table_name="camera_clock")
    op.drop_table("camera_clock")
