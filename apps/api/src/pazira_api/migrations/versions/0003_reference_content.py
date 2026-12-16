"""Resana base contract templates, letter templates and default check-in questions.

Revision ID: 0003
Revises: 0002
Create Date: 2026-10-22

Shared reference rows (``tenant_id`` NULL). Ids are derived from the content key, so re-running
the seed on a fresh database gives the same ids everywhere (handy for support and tests).
"""

import base64
import hashlib
from collections.abc import Sequence
from datetime import UTC, date, datetime

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

from pazira_api.catalog import BASE_TEMPLATES, LETTER_TEMPLATES
from pazira_api.domain.checkins import DEFAULT_QUESTIONS

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CROCKFORD = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ234567", "0123456789ABCDEFGHJKMNPQRSTVWXYZ")


def stable_id(prefix: str, key: str) -> str:
    digest = base64.b32encode(hashlib.sha256(key.encode()).digest()).decode()
    return f"{prefix}_{digest[:26].translate(_CROCKFORD)}"


templates = sa.table(
    "contract_templates",
    sa.column("id", sa.String),
    sa.column("tenant_id", sa.String),
    sa.column("kind", sa.String),
    sa.column("name", sa.String),
    sa.column("description", sa.Text),
    sa.column("language", sa.String),
    sa.column("applies_to", JSONB),
    sa.column("archived", sa.Boolean),
    sa.column("version", sa.Integer),
)
versions = sa.table(
    "template_versions",
    sa.column("id", sa.String),
    sa.column("tenant_id", sa.String),
    sa.column("template_id", sa.String),
    sa.column("number", sa.Integer),
    sa.column("status", sa.String),
    sa.column("title", sa.String),
    sa.column("clauses", JSONB),
    sa.column("variables_schema", JSONB),
    sa.column("rules", JSONB),
    sa.column("limits", JSONB),
    sa.column("guidance", JSONB),
    sa.column("legal_review", JSONB),
    sa.column("approved_at", sa.DateTime(timezone=True)),
    sa.column("valid_from", sa.Date),
    sa.column("snapshot_ok", sa.Boolean),
    sa.column("version", sa.Integer),
)
letters = sa.table(
    "letter_templates",
    sa.column("id", sa.String),
    sa.column("tenant_id", sa.String),
    sa.column("kind", sa.String),
    sa.column("number", sa.Integer),
    sa.column("title", sa.String),
    sa.column("body", sa.Text),
    sa.column("status", sa.String),
    sa.column("legal_review", JSONB),
    sa.column("version", sa.Integer),
)
checkins = sa.table(
    "checkin_templates",
    sa.column("id", sa.String),
    sa.column("tenant_id", sa.String),
    sa.column("milestone", sa.String),
    sa.column("audience", sa.String),
    sa.column("number", sa.Integer),
    sa.column("questions", JSONB),
    sa.column("active", sa.Boolean),
)


def upgrade() -> None:
    op.execute("SELECT set_config('app.bypass_rls', 'on', true)")
    published = datetime(2026, 3, 1, tzinfo=UTC)
    for base in BASE_TEMPLATES:
        template_id = stable_id("tpl", f"base:{base['kind']}")
        op.bulk_insert(
            templates,
            [
                {
                    "id": template_id,
                    "tenant_id": None,
                    "kind": base["kind"],
                    "name": base["name_fa"],
                    "description": base["name_en"],
                    "language": "fa",
                    "applies_to": {},
                    "archived": False,
                    "version": 1,
                }
            ],
        )
        op.bulk_insert(
            versions,
            [
                {
                    "id": stable_id("tv", f"base:{base['kind']}:1"),
                    "tenant_id": None,
                    "template_id": template_id,
                    "number": 1,
                    "status": "approved",
                    "title": base["name_fa"],
                    "clauses": base["clauses"],
                    "variables_schema": base["variables_schema"],
                    "rules": base["rules"],
                    "limits": base["limits"],
                    "guidance": base["guidance"],
                    "legal_review": None,
                    "approved_at": published,
                    "valid_from": date(2026, 3, 21),
                    "snapshot_ok": True,
                    "version": 1,
                }
            ],
        )
    op.bulk_insert(
        letters,
        [
            {
                "id": stable_id("ltp", f"base:{letter['kind']}"),
                "tenant_id": None,
                "kind": letter["kind"],
                "number": 1,
                "title": letter["title_fa"],
                "body": letter["body"],
                "status": "approved",
                "legal_review": None,
                "version": 1,
            }
            for letter in LETTER_TEMPLATES
        ],
    )
    op.bulk_insert(
        checkins,
        [
            {
                "id": stable_id("ctq", f"default:{milestone}:{audience}"),
                "tenant_id": None,
                "milestone": milestone,
                "audience": audience,
                "number": 1,
                "questions": questions,
                "active": True,
            }
            for milestone in ("d30", "d60", "d90")
            for audience, questions in DEFAULT_QUESTIONS.items()
        ],
    )


def downgrade() -> None:
    op.execute("SELECT set_config('app.bypass_rls', 'on', true)")
    for table in ("checkin_templates", "letter_templates", "template_versions", "contract_templates"):
        op.execute(f"DELETE FROM {table} WHERE tenant_id IS NULL")
