# SPDX-License-Identifier: AGPL-3.0-or-later
"""An index on the key of the masks of the details (D-248): the pairs not compared with the masks of
now are found without reading the whole table, which keeps the lines of every pair.

Revision ID: 0042
Revises: 0041
Create Date: 2026-11-28
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0042"
down_revision: str | None = "0041"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index("ix_detail_match_mask_key", "detail_match", ["mask_key"])


def downgrade() -> None:
    op.drop_index("ix_detail_match_mask_key", table_name="detail_match")
