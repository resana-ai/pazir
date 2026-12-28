# Pazira integration checks

Run these checks in a disposable OpenSandbox with Python 3.14 and PostgreSQL 17. Never point the fixtures at live accounts or a production database. The API tests use `uv sync --all-packages --frozen` followed by `uv run --no-sync pytest -q -m "not integration and not llm"`. The recorded run passed 365 tests and deselected 108. No real model invocation was required for these checks.

## Core setup

Install a fresh Core v2 checkout. For the registry checks use commit `ae2e390` with `CORE_PRODUCT_MANIFESTS` pointing to its `deploy/products` directory. Set `CORE_ENV=test`, a new random `CORE_SECRET_KEY` of at least 32 characters, a database URL for a disposable PostgreSQL database, `CORE_PUBLIC_URL=http://localhost:8869` and matching random service credentials in both processes. Keep the same Core key for the lifetime of a database. In the Core checkout run `uv sync --frozen --no-dev`, `uv run resana-core migrate` and `uv run resana-core serve --port 8869`. Verify discovery and JWKS respond before proceeding.

## Consent and prompt registration

1. Use the Mailpit-backed `Core` fixture in `apps/api/tests/realcore.py` for signup, OTP, organisation creation, installation and PKCE. Migrate a separate Pazira database and use a non-superuser runtime role without BYPASSRLS. Issue the API requests through the real ASGI app with the owner's token and `X-Resana-Org`.
2. Follow `test_hires_recorded_in_core_become_drafts_for_hr` in `apps/api/tests/integration/test_new_hires.py`. Record three different Fori hire references through Core with consent false, true and true. Retrieve each real `core.hire` envelope from `platform.outbox` and deliver its payload twice through `pazira_api.events.consumer.handle`. The second delivery must return false.
3. The private hire produced no draft. Confirming the first authorised draft via `POST /v1/new-hires/{id}/confirm` generated tasks. For the other draft fetch the current hire through the platform client and revoke its transfer grant via `DELETE /platform/v1/grants/{id}` as the issuing service. Confirmation then returned 403. Kafka transport and the Fori UI were outside this check.
4. Set `PAZIRA_PLATFORM_CLIENT_SECRET` on both Core and Pazira, configure `PAZIRA_PLATFORM_TOKEN_URL` and `PAZIRA_PLATFORM_API_URL` for that Core, and load `HttpPlatform(Settings())`. Call `await pazira_api.services.copilot.register_prompts(platform)` twice, then `await platform.aclose()`. Query the disposable Core database.

```sql
SELECT prompt_id, registered_by, count(*)
FROM platform.prompt_versions
WHERE product = 'pazira'
GROUP BY prompt_id, registered_by;
```

Both calls registered `handbook_answer` and `welcome_kit` under `prompts/pazira/`. All four PUTs returned 200 and the query returned one version of each under `pazira-api`. This retest resolved the earlier 403 from a registry snapshot missing `core.ai:write`. It covers prompt storage only, without sending data to an AI provider.

The public English entry is `/en`, Persian is `/` and the English guide is `/en/docs`.

## First-week meetings with Vaght

Set `PAZIRA_VAGHT_API_URL` to the trusted Vaght API origin. The production file defaults to `http://vaght-api:8000`. Without a configured origin the service skips partner reads. Load the current Vaght and Pazira manifests in Core. The `pazira-api` client needs the separate `vaght.agenda:read` scope. A scheduling link must explicitly identify a previously created agenda item as `pazira:agd_...` in its `external_ref`. There are no guest details or meeting times on the event bus.

1. Start Vaght after `python -m vaght_api.migrate upgrade head` with its own PostgreSQL database and the same Core issuer. Install Vaght in the test organisation. Get a `vaght-web` PKCE token with event type, booking, schedule and link permissions. Give the Pazira owner both tasks read and tasks write scopes.
2. After confirming the new hire, call `await verify_agenda(runtime, pazira, new_hire_id, vaght, vaght_auth, vaght_db)` from [the smoke test](../scripts/verify_agenda.py). Use the live Pazira application runtime, an authenticated `httpx.AsyncClient` for the owner, a fresh public Vaght client, Vaght owner's Authorization and X-Resana-Org headers and a read-capable `asyncpg` connection to the test Vaght outbox.
3. In two runs with Core `ae2e390` and Vaght `d66a7b5`, the host created a link and a synthetic guest booked, rescheduled and cancelled through the public APIs. Both scoped meeting lookups succeeded. The consumer moved both timestamps to the new booking, removed the meeting on cancellation and ignored all three duplicate deliveries. The harness delivered the original PostgreSQL outbox bytes directly. Kafka routing and retry policy remain separate deployment checks.

## Agent schedule preview

With an installed organisation, an HR bearer token with `pazira.tasks:read`, and the matching `X-Resana-Org`, send JSON-RPC `tools/call` over `POST /mcp/`. Use `Accept: application/json, text/event-stream`. Pick the default `onboarding_template_id` from `list_onboarding_templates`. Pass that ID to `draft_onboarding_plan`, once with `start_date` set to `2026-12-24` and once without. The planner returns the tenant's tasks in due-date order plus the insurance reminder and personnel file. It uses the same business calendar as onboarding.

The isolated Core and PostgreSQL check returned eight tasks and no assignee IDs or access lists. The new organisation still had zero draft hires. A malformed date, unknown template, missing task scope and employee token returned `validation-error`, `not-found`, `insufficient-scope` and `forbidden` respectively. The test used ASGI transport and a real Core-issued token. The manifest test now checks exact agreement with the installed tools and their access classes.

For document status call `list_documents`. Use `request_document` to request another document subject to the outward-action approval rules. Assign a task with `update_onboarding_task` and `assignee_user_id`. Previewing a template does not start onboarding or apply a plan.

## Daily action lists

HR can review the first-week preparation lists for upcoming starters. Select an unpublished agenda, unsigned contract, document gap or open task to enter the matching area of the hire record. The lists use the current readiness gaps from the new-hire API and respect the dashboard’s at-risk filter. Each count describes hires needing that type of action. A hire can appear under several headings.

Use the category controls to switch lists and page through four rows at a time. Export counts produces a CSV with category, loaded count and coverage. It contains no names, titles, dates, contact data, URLs, record IDs or amounts. The data comes from up to 100 records per source query. The interface marks an incomplete page and distinguishes inaccessible lists from zero results. For the focused component tests run `pnpm exec vitest run --maxWorkers=1 src/components/daily-actions.test.tsx` from `apps/web` in OpenSandbox. The tests exercise the component with synthetic inputs and do not require live accounts.

## Browser checks

Use Node 24 and the repository's pinned pnpm in an isolated sandbox. From the product root run `pnpm install --frozen-lockfile --filter web...`, then run `pnpm exec tsc --noEmit` in `apps/web`. Start the app there using `pnpm exec next dev -H localhost -p 3660`. In Moaref and Pazira, run `node scripts/brand-assets.mjs` in the same directory before starting Next.

Use Chromium with a clean browser context and a light OS preference. Open both languages at desktop width and Persian at 390 × 844. Check that the document fits the viewport and starts dark. Hover and click the third illustrated object, move away, press Escape, then Space. Inspect the selected stage and its pressed state. Verify that the illustration has no motion button and that reduced motion disables the loop. Open the Onboarding menu. Check that the grouped chapters have a search field. Confirm the handbook, AI workflows, integrations and API links have localized destinations, for example `/reference/index.html?lang=fa&section=api`. Close with Escape and visit the guide. The same reference link should appear in the integrations group. Press `/`, search for a section title, try an unmatched query, clear with Escape, select the second illustrated step and expand troubleshooting. Finally choose light mode and navigate again to verify the choice persists.

The [screenshots](media/hire/) are real Next.js pages captured by Playwright in OpenSandbox on 20 December 2026. The browser checks used the Python Playwright driver. The repository includes a matching TypeScript regression test in `apps/web/e2e/workflow.spec.ts`.

The full standalone Next.js production build and separate `tsc --noEmit` run passed on Node 24 in a 1,450 MiB sandbox. The sandbox configuration set Next’s experimental CPU count to one and skipped the duplicate in-build type check. Serve the standalone app on port 3000 with `HOSTNAME=0.0.0.0` and the public origin set to `http://localhost:3000`. Use the same `public` and `.next/static` directories as the built app. In Chromium test both 1440 × 1000 and 390 × 844. Verify Estedad loads for Persian and that the workspace fits without sideways page scrolling.

In the full build, the browser used a fresh Core owner session created through signup and an SMTP-delivered OTP. Visiting `/api/auth/login?returnTo=/dashboard` completed the normal authorization-code and PKCE flow, set the server session and rendered the real API data. Selecting the risk filter and the next calendar week kept both selections. The upcoming list includes confirmed onboarding drafts awaiting invitations and omits grants awaiting HR confirmation. On the confirmed hire’s Tasks tab, the browser generated the first-day plan, checked the three Agenda references for Vaght and opened the publishing confirmation. It closed the dialog before sending invitations. See the [first-week plan on mobile](media/hire/pazira-agenda.png). The sidebar collapsed and reopened, and the Persian dashboard fit the 390-pixel viewport. See [desktop](media/hire/pazira-workspace.png) and [mobile](media/hire/pazira-workspace-mobile.png) captures.

In a clean dark context, inspect the CSS variables on the root element. Both the public site and the signed-in dashboard should use `#090909` for the canvas, `#121212` and `#1b1b1b` for surfaces, `#2b2b2b` for borders, `#f6f6f6` for text and actions, and `#ababab` for muted text. In the dashboard check that the header has no background image or border, the metric group has a one-pixel rule, and its cells have no corner rounding.

On a 1440-pixel screen the dashboard illustration measured 346 × 274 pixels. Focus a workflow stage, pin it with Space and release with Escape. Verify that there is no play or pause button. Open the [expanded viewer](media/hire/pazira-explore.png), hover over a labeled step and pin it. Inspect the explanation below the illustration and close with Escape. At 390 pixels, reopen it and verify the content fits the dialog width. Close it with the close button.

## Deployment configuration

Set the required variables for a disposable environment and run `docker-compose -f compose.production.yaml config --quiet`. The OpenSandbox run used Compose 2.26.1 and temporary variable values. It validated service configuration and dependencies. No Docker daemon, running production image or live Coolify service was tested here. See [the deployment guide](production-compose.md).

## Core playbook handoffs

Production Compose points `RESANA_WORKFLOWS_URL` at `CORE_PUBLIC_URL` followed by `/copilot`. Set an HTTPS endpoint explicitly to override it. HTTP loopback addresses are accepted for isolated testing. Set the variable to an empty value in a standalone process with no Copilot service. The optional inline chat setting `RESANA_COPILOT_URL` is a fallback when the workflow variable is absent. Each handoff requires a valid Core organisation. Product sign-in alone grants no Core permissions.

From the HR dashboard, select an onboarding template. `onboarding_preview` receives only the selected template ID in a URL fragment. If no template is selected, enter it in Core. The `first_week` workflow prepares onboarding status followed by the first-week agenda. The operator enters the hire ID inside Core. It never appears in the link.

Each link opens a review in a new tab without a referrer. Confirm the organisation, language and named playbook. Check that no agent run starts until the operator explicitly requests it in Core. Never put a candidate identifier, private message or contact detail into a URL. The standard links carry only the organisation, locale and playbook. Optional fragments can still appear in browser history.

Inside OpenSandbox, run the following from `apps/web` with workspace dependencies installed.

```bash
node node_modules/vitest/vitest.mjs run --maxWorkers=1 copilot command-palette src/components/daily-actions.test.tsx
node node_modules/typescript/bin/tsc --noEmit
```

## First-week follow-through

Start with a disposable hire whose onboarding tasks have been created. In **New hires → Tasks** the review combines every visible task page. Overdue requires a pending, active task with a due date before today in Tehran. Week one includes open work due on the hire's start date and the subsequent six dates. The filters can overlap. A waiting task may have an unopened gate or a prerequisite. The server checks prerequisites, including tasks outside the assignee's view.

HR and the hire's manager can create a follow-up for themselves or change a date. The checklist, notes, completion and reopening actions use task-level authorization. The two fixed HR tasks stay restricted. A personal notification opens `/tasks/{id}` with the individual task and brief role information. Access to the full hire file is checked separately.

A task read returns a version. Both the individual and hire views send its quoted value as `If-Match` to `PATCH /v1/tasks/{task_id}`. The server compares it under the task row lock. On a stale edit, HTTP 412 and `version_conflict` let the panel keep unsaved text and explain how to recover. Existing API clients can still omit the header.

1. In a fresh OpenSandbox, migrate the Pazira database with an owner connection and run the API under the non-owner application role without RLS bypass. Configure Core in test mode, sandbox-only mail capture and the Pazira product manifest.
2. Create two separate Core users and organizations. Install Pazira in both. Obtain PKCE sessions with task read and write scopes and with hire read and write scopes. Use the first organization to record a consented Fori hire in Core and confirm the resulting Pazira draft. Create two authenticated `httpx.AsyncClient` instances, each bound to its own bearer token and `X-Resana-Org` header.
3. In an async test, call `await verify_task_followthrough(client, other_org_client, hire_id)` from [the API check](../scripts/verify_task_followthrough.py). This writes one required follow-up to the disposable hire and exercises late work, tenant isolation, rescheduling, stale writes, completion and reopening. The follow-up remains open for browser checks.
4. Sign into the standalone web app with the first session. Open the hire's Tasks tab. Check the Week one filter and open the late task titled “Review workspace access” in two tabs. Change and save notes in the first. Save different text in the second. Verify the stale notice and retained draft. Reload the first tab, complete the work, filter by Closed and reopen it.
5. Create a personal reminder. Open it from My tasks and check the individual task page, then review the hire in Persian at 390 pixels. Use no live identities, invitations or provider accounts.

### Contextual Copilot in New hires

Configure `RESANA_WORKFLOWS_URL` with the Core HTTPS address ending in `/copilot` or use a local Core address in OpenSandbox. `RESANA_COPILOT_URL` is the fallback. Sign in as a member of the HR team with a confirmed active Core membership. Open New hires in each language and inspect the first header action. The English label is “Copilot · Check week one”. Its destination should contain only the Core organisation, current language, `playbook=first_week` and `guidance=risks`. Core asks for the hire ID separately. Changing list filters must leave the destination unchanged. Opening the link must not execute a playbook. Sign out or remove both environment settings and check that the Core action is absent when unavailable.

In OpenSandbox, run the web project’s `vitest run src/components/copilot-workflows.test.tsx` and `playwright test e2e/workflow.spec.ts` against the local web server. Use synthetic organisations only. Earlier dashboard captures may still show the retired motion control.

### Release checks for agents

In a disposable OpenSandbox, validate `compose.production.yaml` with Docker Compose using temporary values and keep its expanded output private. Run the migration service against a fresh PostgreSQL database. Use separate migration and runtime roles. The API role should have no superuser or row security bypass privileges. Grant usage on the application schema, the required data access on application tables and usage on sequences. Set default privileges as the migration owner for future tables and sequences. Keep the version table under migration control.

The secret for the client-credentials grant comes from `PAZIRA_PLATFORM_CLIENT_SECRET` in `compose.production.yaml`. Configure `CORE_INTERNAL_URL` for token exchange and the matching `CORE_PUBLIC_URL` issuer. Load the manifest in Core, then verify the API service host `pazira-api:8000` appears in the MCP host allowlist. The POST endpoint must answer at both `/mcp` and `/mcp/` with redirects disabled. Preserve the authorization header.

Use `pytest -q apps/api/tests/unit/test_contracts.py apps/api/tests/unit/test_gateway_routes.py apps/api/tests/unit/test_manifest_tools.py` in OpenSandbox. These route checks exercise the MCP transport and reject an untrusted host. Prompt registration is disabled in the route test to keep it independent of Core. Run a separate authenticated delegated call from the intended Core instance before release.
