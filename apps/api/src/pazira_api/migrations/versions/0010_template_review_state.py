"""Keep intermediate legal decisions private to the locked contract template revision."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("template_versions", sa.Column("review_state", JSONB(), nullable=True))


def downgrade() -> None:
    op.execute("SELECT set_config('app.bypass_rls', 'on', true)")
    active = op.get_bind().scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM template_versions WHERE status = 'in_review' "
            "AND review_state->>'required' = '2')"
        )
    )
    if active:
        raise RuntimeError("Finish or return all two-person reviews before downgrading")
    op.drop_column("template_versions", "review_state")
