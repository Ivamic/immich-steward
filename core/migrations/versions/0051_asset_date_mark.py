# SPDX-License-Identifier: AGPL-3.0-or-later
"""The user's word on the date a photo was taken (D-320): wrong, or right only to the day, the
month or the year.

Revision ID: 0051
Revises: 0050
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0051"
down_revision: str | None = "0050"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("asset", sa.Column("date_mark", sa.String(8), nullable=True))


def downgrade() -> None:
    op.drop_column("asset", "date_mark")
