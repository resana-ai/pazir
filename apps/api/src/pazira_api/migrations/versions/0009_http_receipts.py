"""Durable tenant HTTP replay receipts. Responses are encrypted before storage."""

import sqlalchemy as sa
from alembic import op

from pazira_api.migrations.rls import disable_rls, enable_rls

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "http_receipts",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("tenant_id", sa.String(40), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("authority", sa.String(64), nullable=False),
        sa.Column("payload", sa.Text(), nullable=True),
        sa.Column("erase_with_hires", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_http_receipts_tenant_id", "http_receipts", ["tenant_id"])
    op.create_index("ix_http_receipts_expires_at", "http_receipts", ["expires_at"])
    enable_rls("http_receipts")


def downgrade() -> None:
    disable_rls("http_receipts")
    op.drop_table("http_receipts")
