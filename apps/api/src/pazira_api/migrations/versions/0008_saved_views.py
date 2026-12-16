"""Private onboarding board filters. The name and filters share one encrypted payload."""

import sqlalchemy as sa
from alembic import op

from pazira_api.migrations.rls import disable_rls, enable_rls

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "saved_hire_views",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("tenant_id", sa.String(40), nullable=False),
        sa.Column("owner_id", sa.String(80), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
    )
    op.create_index("ix_saved_hire_views_tenant_id", "saved_hire_views", ["tenant_id"])
    op.create_index("ix_saved_hire_views_owner_id", "saved_hire_views", ["owner_id"])
    enable_rls("saved_hire_views")


def downgrade() -> None:
    disable_rls("saved_hire_views")
    op.drop_table("saved_hire_views")
