# SPDX-License-Identifier: AGPL-3.0-or-later
"""The owner of an album, to mark the albums shared with the account in the filter (D-289).

Revision ID: 0048
Revises: 0047
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0048"
down_revision: str | None = "0047"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("album", sa.Column("owner_name", sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column("album", "owner_name")
