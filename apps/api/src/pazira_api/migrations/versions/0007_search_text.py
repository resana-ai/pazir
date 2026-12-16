"""Keep the normalized spelling of each row in sync on insert and update."""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

# Keep the original expression here so migration history stays reproducible.
SEARCH_TO = "ییی" + "ک" + "هه" + "اااا" + "و" + "0123456789" * 2
SEARCH_FROM = (
    "يىئكةۀأإٱآؤ"
    "۰۱۲۳۴۵۶۷۸۹"
    "٠١٢٣٤٥٦٧٨٩"
    " \t\n-_.,()/\u00a0\u0640\u200b\u200c\u200d\u200e\u200f\u060c"
    "\u064b\u064c\u064d\u064e\u064f\u0650\u0651\u0652\u0670"
)
SEARCH_EXPRESSION = (
    "translate(lower(name_fa || position_title || coalesce(department, '')), "
    f"'{SEARCH_FROM}', '{SEARCH_TO}')"
)


def upgrade() -> None:
    op.add_column(
        "new_hires",
        sa.Column("search_text", sa.Text(), sa.Computed(SEARCH_EXPRESSION, persisted=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("new_hires", "search_text")
