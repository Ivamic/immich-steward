# SPDX-License-Identifier: AGPL-3.0-or-later
"""Drops the module jobs still to run whose photo is gone (#37): removing a photo removed its runs
but not its jobs, and a worker that came across one got an error on every request. The app drops
such jobs itself from now on; this clears the ones left by earlier versions at once.

Revision ID: 0043
Revises: 0042
Create Date: 2026-12-03
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0043"
down_revision: str | None = "0042"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        DELETE FROM job j
        WHERE j.kind = 'module'
          AND j.status IN ('queued', 'running')
          AND NOT EXISTS (SELECT 1 FROM module_run r WHERE r.job_id = j.id)
        """
    )


def downgrade() -> None:
    # Nothing to put back: the jobs had nothing to run.
    pass
