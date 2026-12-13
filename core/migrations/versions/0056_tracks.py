# SPDX-License-Identifier: AGPL-3.0-or-later
"""GPS tracks: their devices, the cameras that went with them, the files and the points (D-329).

Revision ID: 0056
Revises: 0055
Create Date: 2026-12-11
"""

import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, REAL, UUID

revision: str = "0056"
down_revision: str | None = "0055"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _account() -> sa.Column[uuid.UUID]:
    return sa.Column(
        "account_id",
        UUID(as_uuid=True),
        sa.ForeignKey("account.id", ondelete="CASCADE"),
        nullable=False,
    )


def _device(primary: bool = False) -> sa.Column[uuid.UUID]:
    return sa.Column(
        "device_id",
        UUID(as_uuid=True),
        sa.ForeignKey("track_device.id", ondelete="CASCADE"),
        nullable=False,
        primary_key=primary,
    )


def upgrade() -> None:
    op.create_table(
        "track_device",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        _account(),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("signs", JSONB(), nullable=False),
        sa.Column("mine", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("confirmed", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_track_device_account_id", "track_device", ["account_id"])
    op.create_table(
        "track_device_camera",
        _device(primary=True),
        sa.Column("camera", sa.String(512), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "track_file",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        _account(),
        _device(),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("format", sa.String(32), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("points", sa.Integer(), nullable=False),
        sa.Column("added", sa.Integer(), nullable=False),
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("account_id", "sha256", name="uq_track_file_sha256"),
    )
    op.create_index("ix_track_file_account_id", "track_file", ["account_id"])
    op.create_index("ix_track_file_device_id", "track_file", ["device_id"])
    op.create_table(
        "track_point",
        _device(primary=True),
        sa.Column("at", sa.DateTime(timezone=True), primary_key=True),
        sa.Column("latitude", sa.Float(), nullable=False),
        sa.Column("longitude", sa.Float(), nullable=False),
        sa.Column("altitude", REAL(), nullable=True),
        sa.Column("accuracy", REAL(), nullable=True),
        sa.Column("utc_offset_min", sa.Integer(), nullable=True),
        sa.Column(
            "file_id",
            UUID(as_uuid=True),
            sa.ForeignKey("track_file.id", ondelete="CASCADE"),
            nullable=False,
        ),
    )
    op.create_index("ix_track_point_file_id", "track_point", ["file_id"])


def downgrade() -> None:
    op.drop_index("ix_track_point_file_id", table_name="track_point")
    op.drop_table("track_point")
    op.drop_index("ix_track_file_device_id", table_name="track_file")
    op.drop_index("ix_track_file_account_id", table_name="track_file")
    op.drop_table("track_file")
    op.drop_table("track_device_camera")
    op.drop_index("ix_track_device_account_id", table_name="track_device")
    op.drop_table("track_device")
