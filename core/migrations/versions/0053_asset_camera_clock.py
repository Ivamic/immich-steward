# SPDX-License-Identifier: AGPL-3.0-or-later
"""The camera clock of a photo apart from the time Immich shows (D-322): Immich moves the clock of
a photo without a zone to the zone of its location once it has one.

The photos with a zone name are told by the next sync (`steward.camera_clock.settle`).

Revision ID: 0053
Revises: 0052
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0053"
down_revision: str | None = "0052"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("asset", sa.Column("immich_local_at", sa.DateTime(timezone=False)))
    op.add_column("asset", sa.Column("clock_zone", sa.String(16), nullable=True))
    op.execute("UPDATE asset SET immich_local_at = local_taken_at")
    op.alter_column("asset", "immich_local_at", nullable=False)
    op.execute(
        """
        UPDATE asset SET clock_zone = CASE
            WHEN time_zone IS NULL THEN 'none'
            WHEN time_zone ~ '^UTC([+-][0-9]{1,2}(:[0-9][0-9])?)?$' THEN 'file'
            WHEN taken_at IS NULL OR local_taken_at = timezone('UTC', taken_at) THEN 'same'
        END
        """
    )


def downgrade() -> None:
    op.execute("UPDATE asset SET local_taken_at = immich_local_at")
    op.drop_column("asset", "clock_zone")
    op.drop_column("asset", "immich_local_at")
