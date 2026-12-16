"""The company handbook behind the onboarding copilot.

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-06

HR's handbook articles live with the organisation's settings (row-level security already covers
``org_settings``); the portal's "Ask Pazira" ranks them with Resana Core's AI layer.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "org_settings",
        sa.Column("knowledge", JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
    )


def downgrade() -> None:
    op.drop_column("org_settings", "knowledge")
