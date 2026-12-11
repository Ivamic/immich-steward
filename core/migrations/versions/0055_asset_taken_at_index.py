# SPDX-License-Identifier: AGPL-3.0-or-later
"""The moments the photos were taken, by account: "Nearby in time" of the gallery compares two
photos whose zones are in their files by them (D-322в, D-327).

Revision ID: 0055
Revises: 0054
Create Date: 2026-12-11
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0055"
down_revision: str | None = "0054"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index("ix_asset_account_taken_at", "asset", ["account_id", "taken_at"])


def downgrade() -> None:
    op.drop_index("ix_asset_account_taken_at", table_name="asset")
