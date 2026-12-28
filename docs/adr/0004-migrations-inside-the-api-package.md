# 4. Alembic migrations ship inside the API package

- Status: accepted
- Date: 2026-10-22

## Context

The handbook shows `apps/api/migrations/` next to the package and a PreSync Job running
`alembic upgrade head`. The runtime image installs the API as a non-editable wheel with a read-only
root filesystem and no `alembic.ini`.

## Decision

Migrations live in `src/pazira_api/migrations/` and run with `python -m pazira_api.migrate upgrade
head`, which builds the Alembic configuration in code. The same module runs in the Argo CD PreSync
Job, in `compose.yaml` (`migrate` service) and in the integration tests. `apps/api/alembic.ini`
remains for developers who prefer the `alembic` CLI.

Every migration is expand/contract: it must be safe while the previous release still runs, because
the Job runs before the new pods. Tenant tables call `enable_rls()` in the same migration.

## Consequences

One artefact (the API image) carries code and schema together; there is no drift between them.
