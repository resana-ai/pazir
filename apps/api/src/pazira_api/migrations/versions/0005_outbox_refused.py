"""A row that was refused for good keeps that mark, so that the operator can find and count it.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-24
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("outbox", sa.Column("refused", sa.String(length=20), nullable=True))
    op.create_index(
        "ix_outbox_refused", "outbox", ["refused"], postgresql_where="refused IS NOT NULL"
    )


def downgrade() -> None:
    # the version before publishes everything that waits; these two topics never go on the bus, so
    # they are closed and kept (docs/runbooks tells how to open them again)
    op.execute(
        "UPDATE outbox SET published_at = now() "
        "WHERE topic IN ('incoming', 'core-dsr-answers') AND published_at IS NULL"
    )
    op.drop_index("ix_outbox_refused", table_name="outbox")
    op.drop_column("outbox", "refused")
