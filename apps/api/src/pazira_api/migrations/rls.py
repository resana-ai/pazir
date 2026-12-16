"""Row-Level Security for tenant tables (handbook §6.6); call from a migration after creating one.

``app.bypass_rls`` is a guard against forgotten tenant filters in application code, not a security
boundary against SQL injection: only :func:`pazira_api.db.system_session` sets it.
"""

from alembic import op

POLICY = (
    "tenant_id = current_setting('app.tenant_id', true) "
    "OR current_setting('app.bypass_rls', true) = 'on'"
)


def enable_rls(table: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY tenant_isolation ON {table} USING ({POLICY}) WITH CHECK ({POLICY})")


def disable_rls(table: str) -> None:
    op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
    op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")


def enable_shared_rls(table: str) -> None:
    """Rows with ``tenant_id IS NULL`` are Resana's shared reference rows (base templates,
    official holidays): every organisation reads them, only system work writes them."""
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY tenant_isolation ON {table} "
        f"USING (tenant_id IS NULL OR {POLICY}) WITH CHECK ({POLICY})"
    )
