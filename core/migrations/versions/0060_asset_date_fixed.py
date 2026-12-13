# SPDX-License-Identifier: AGPL-3.0-or-later
"""The date of a photo set right by the user (D-335): its clock and zone before, to put back.

Revision ID: 0060
Revises: 0059
Create Date: 2026-12-13
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0060"
down_revision: str | None = "0059"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("asset", sa.Column("date_fixed_from", sa.DateTime(timezone=False)))
    op.add_column("asset", sa.Column("date_fixed_zone", sa.String(16)))


def downgrade() -> None:
    op.drop_column("asset", "date_fixed_zone")
    op.drop_column("asset", "date_fixed_from")
