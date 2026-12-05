# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the gallery shows of a photo's media: video length, Live Photo, 360 degrees (D-289).

The next sync of each account is a full one, which fills them in for the photos already known.

Revision ID: 0047
Revises: 0046
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision: str = "0047"
down_revision: str | None = "0046"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("asset", sa.Column("duration_s", sa.Float(), nullable=True))
    op.add_column("asset", sa.Column("live_video_id", UUID(as_uuid=True), nullable=True))
    op.add_column("asset", sa.Column("projection", sa.String(32), nullable=True))
    op.execute("UPDATE account SET full_synced_at = NULL")


def downgrade() -> None:
    op.drop_column("asset", "projection")
    op.drop_column("asset", "live_video_id")
    op.drop_column("asset", "duration_s")
