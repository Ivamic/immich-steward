# SPDX-License-Identifier: AGPL-3.0-or-later
"""The user's word on how exact the location of a photo is (D-321): known only to the country,
the region, the city or the district.

Revision ID: 0052
Revises: 0051
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0052"
down_revision: str | None = "0051"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("asset", sa.Column("place_mark", sa.String(8), nullable=True))


def downgrade() -> None:
    op.drop_column("asset", "place_mark")
