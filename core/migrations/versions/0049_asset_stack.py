# SPDX-License-Identifier: AGPL-3.0-or-later
"""The Immich stack a photo is in, and whether the key of the account may read the stacks.

Filled in by the next sync, which reads all the stacks at once (`GET /stacks`).

Revision ID: 0049
Revises: 0048
Create Date: 2026-12-08
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision: str = "0049"
down_revision: str | None = "0048"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("asset", sa.Column("stack_id", UUID(as_uuid=True), nullable=True))
    op.add_column(
        "asset",
        sa.Column("stack_primary", sa.Boolean(), nullable=False, server_default="false"),
    )
    op.add_column(
        "account",
        sa.Column("stacks_readable", sa.Boolean(), nullable=False, server_default="false"),
    )


def downgrade() -> None:
    op.drop_column("account", "stacks_readable")
    op.drop_column("asset", "stack_primary")
    op.drop_column("asset", "stack_id")
