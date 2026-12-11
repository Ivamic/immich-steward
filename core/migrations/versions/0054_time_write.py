# SPDX-License-Identifier: AGPL-3.0-or-later
"""The dates Steward wrote in Immich with the shift of the camera clock, to undo them (D-322, 3b).

Revision ID: 0054
Revises: 0053
Create Date: 2026-12-11
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision: str = "0054"
down_revision: str | None = "0053"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("asset", sa.Column("written_shift_s", sa.Integer(), nullable=True))
    op.create_table(
        "time_write",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "account_id",
            UUID(as_uuid=True),
            sa.ForeignKey("account.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("batch_id", UUID(as_uuid=True), nullable=False),
        sa.Column(
            "asset_id",
            UUID(as_uuid=True),
            sa.ForeignKey("asset.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("camera", sa.String(512), nullable=False),
        sa.Column("shift_s", sa.Integer(), nullable=False),
        sa.Column("written", sa.String(40), nullable=False),
        sa.Column("before", sa.String(40), nullable=False),
        sa.Column("written_taken_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("before_shown", sa.DateTime(timezone=False), nullable=False),
        sa.Column("before_taken_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("before_time_zone", sa.String(64), nullable=True),
        sa.Column("before_clock_zone", sa.String(16), nullable=True),
        sa.Column("before_shift_s", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("undone_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_time_write_account_id", "time_write", ["account_id"])
    op.create_index("ix_time_write_batch_id", "time_write", ["batch_id"])
    op.create_index("ix_time_write_asset_id", "time_write", ["asset_id"])


def downgrade() -> None:
    op.drop_index("ix_time_write_asset_id", table_name="time_write")
    op.drop_index("ix_time_write_batch_id", table_name="time_write")
    op.drop_index("ix_time_write_account_id", table_name="time_write")
    op.drop_table("time_write")
    op.drop_column("asset", "written_shift_s")
