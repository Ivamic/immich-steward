# SPDX-License-Identifier: AGPL-3.0-or-later
"""The locations cleared on the Day, to put them back (D-356).

Revision ID: 0063
Revises: 0062
Create Date: 2026-12-24
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0063"
down_revision: str | None = "0062"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "location_clear",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=False),
        sa.Column("asset_id", sa.Uuid(), nullable=False),
        sa.Column("day", sa.Date(), nullable=True),
        sa.Column("latitude", sa.Float(), nullable=False),
        sa.Column("longitude", sa.Float(), nullable=False),
        sa.Column("place_mark", sa.String(length=8), nullable=True),
        sa.Column("left_latitude", sa.Float(), nullable=True),
        sa.Column("left_longitude", sa.Float(), nullable=True),
        sa.Column("change_ids", postgresql.JSONB(), nullable=False),
        sa.Column("untagged", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("undone_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["account_id"], ["account.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["asset_id"], ["asset.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in ("account_id", "batch_id", "asset_id"):
        op.create_index(f"ix_location_clear_{column}", "location_clear", [column])


def downgrade() -> None:
    op.drop_table("location_clear")
    # The version before knows no "cleared".
    op.execute("UPDATE location_change SET status = 'undone' WHERE status = 'cleared'")
