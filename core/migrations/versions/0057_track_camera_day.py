# SPDX-License-Identifier: AGPL-3.0-or-later
"""A camera goes with a track device on a day, not on every day of it (D-329).

A link made before goes to every day the device has points on (local dates: by the offset the
point tells, else by its longitude).

Revision ID: 0057
Revises: 0056
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0057"
down_revision: str | None = "0056"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("track_device_camera", sa.Column("day", sa.Date(), nullable=True))
    op.execute(
        """
        INSERT INTO track_device_camera (device_id, camera, day, created_at)
        SELECT DISTINCT l.device_id, l.camera,
            (p.at AT TIME ZONE 'UTC' + make_interval(
                mins => COALESCE(p.utc_offset_min, (round(p.longitude / 15) * 60)::int)
            ))::date,
            l.created_at
        FROM track_device_camera l
        JOIN track_point p ON p.device_id = l.device_id
        WHERE l.day IS NULL
        """
    )
    op.execute("DELETE FROM track_device_camera WHERE day IS NULL")
    op.alter_column("track_device_camera", "day", nullable=False)
    op.drop_constraint("track_device_camera_pkey", "track_device_camera", type_="primary")
    op.create_primary_key(
        "track_device_camera_pkey", "track_device_camera", ["device_id", "camera", "day"]
    )


def downgrade() -> None:
    op.execute(
        """
        DELETE FROM track_device_camera a USING track_device_camera b
        WHERE a.device_id = b.device_id AND a.camera = b.camera AND a.day > b.day
        """
    )
    op.drop_constraint("track_device_camera_pkey", "track_device_camera", type_="primary")
    op.drop_column("track_device_camera", "day")
    op.create_primary_key(
        "track_device_camera_pkey", "track_device_camera", ["device_id", "camera"]
    )
