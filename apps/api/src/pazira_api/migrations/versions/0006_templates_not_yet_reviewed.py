"""Resana's own templates said that a labour lawyer had read them. Nobody has, so the claim goes.

The date of that review goes too. When a lawyer has read a text, a later migration writes down who
it was and when.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-25
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

HONEST = (
    "این قالب را هنوز وکیل کار بررسی نکرده و جای مشاوره‌ی حقوقی را نمی‌گیرد؛ "
    "قبل از استفاده آن را به وکیل خودتان نشان بدهید."
)
OLD_SUMMARY = (
    "این قالب با بازبینی وکیل کار تهیه شده و جایگزین مشاوره‌ی حقوقی نیست؛ "
    "تصمیم استفاده با کارفرماست."
)


def upgrade() -> None:
    op.execute("SELECT set_config('app.bypass_rls', 'on', true)")
    # copies that an organisation made of our text carry the same sentence
    op.execute(
        sa.text(
            "UPDATE template_versions "
            "SET guidance = jsonb_set(guidance, '{summary_fa}', to_jsonb(CAST(:honest AS text))) "
            "WHERE guidance ->> 'summary_fa' = :old"
        ).bindparams(honest=HONEST, old=OLD_SUMMARY)
    )
    for table in ("template_versions", "letter_templates"):
        # Only the exact attribution inserted by revision 0003 was invented. Preserve
        # any employer or subsequently recorded review, including on the base version.
        op.execute(
            sa.text(
                f"UPDATE {table} SET legal_review = NULL "
                "WHERE tenant_id IS NULL AND (legal_review = 'null'::jsonb OR "
                "(legal_review ->> 'reviewer' = :reviewer AND legal_review ->> 'org' = :org))"
            ).bindparams(reviewer="وکیل کار همکار رسانا", org="Resana AI")
        )


def downgrade() -> None:
    """Nothing to bring back: the claim was wrong."""
