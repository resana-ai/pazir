# Developing Pazira

[Product overview](README.md) · [Installation](docs/guide/en/deployment.md) · [API and tool inventory](docs/guide/en/interfaces.md)

## About Pazira

Pazira is onboarding and contracts software. It takes a new hire from the accepted offer to the end of probation: HR sends an offer and a contract that has been checked against labour law, the new hire signs on a phone with a one-time code and completes their file in a portal, and everyone with something to do before day one (HR, IT, the manager, a buddy) gets tasks with deadlines. Check-ins on days 30, 60 and 90 and a probation decision that takes two people close the loop.

| | |
| --- | --- |
| **Who uses it** | HR and people-operations teams, managers, IT and buddies who have onboarding tasks, the signatory who countersigns contracts, and the new hire, through a phone-first portal that needs no account. |
| **Where it fits** | Pazira is the step after hiring in the Resana Hire Stack. A hire made in Kadr, Fori or Niroo arrives as an onboarding draft, and a passed probation tells Moaref that a referral reward is due. Resana Core provides identity, notifications, files and PDFs, and **Ask Pazira** answers a new hire's questions from the company handbook. |
| **On its own** | Pazira works for any organisation without Kadr or Fori: new hires are added by hand or imported from a CSV file. |
| **Built with** | Python 3.14 and FastAPI, Next.js 16 and React 19, PostgreSQL, Kafka-compatible events, and Helm charts for Kubernetes. |

## What it does

Pazira takes a new hire from the accepted offer to the end of probation. It connects to Resana Core for identity, organisations, notifications, files, PDFs, billing and the audit log, and on the Resana Hire Stack every page starts with Resana Copilot.

### Copilot beside the work

Copilot is on every page: an ask bar with questions that fit the page, a "Brief me on this page" chip, and a chat that opens beside the work. It shows each step it takes, and anything that changes something waits for a yes.

### Offer and contract

A stand-alone offer, contract templates with legal review and versions, labour-law checks (minimum wage, probation length, fixed-term limits), sending, the new hire's signature on the phone with a one-time code, the employer's countersignature, void and replace, and bulk sending.

New contract template submissions require two independent legal reviewers by default. The [review guide](docs/contract-template-review.md) explains eligibility, migration 0010, stale revisions, returns and retries.

### Portal for the new hire

`/welcome/<code>`: consent with the purpose of every field, the offer, the contract, personal details, Sheba, documents with resumable uploads, the equipment receipt, the first week, the team, 30/60/90-day check-ins and "my data". HR can have the portal's welcome note drafted with AI and edit it before saving.

### Team checklists

Onboarding templates per role; tasks for HR, IT, the manager, the buddy and the new hire with gates and dependencies; reminders and escalations; a private calendar feed. "My tasks" opens with an AI triage of what to do first.

### Day-one readiness

Every new hire is `ready`, `at_risk` or `blocked`, with the gaps behind it, and a digest goes out three days before the start. A new hire's file opens with an AI read of whether they will be ready and what should happen next.

### Calendar

A Jalali month with first days, signing deadlines, check-ins, ends of probation and tasks due on the day they fall, with official and company holidays marked; the week ahead on the dashboard; the same days as an `.ics` file.

### Check-ins and probation

Check-ins on days 30, 60 and 90 (free text stays private unless shared), the probation form, two matching human decisions, and letters. An AI classifier sorts each answered check-in (doing well, worth a follow-up, needs attention) and says why.

### Reports

Seven reports, one page each, with filters and a CSV of what is shown. "Explain this" reads the report's own rows and says what stands out.

### Privacy by design

Identity documents are encrypted and visible only to named readers, links are watermarked and last 60 seconds, and there are retention rules, legal hold, and data-subject export and erasure.

### Connected, never required

Drafts arrive from Kadr, Fori and Niroo hires and meetings from Vaght; agents get MCP tools, and outward and critical actions need a person.

## Screens

The HR panel (`apps/web`; Persian at `/…`, English at `/en/…`):

| Route | What it is for |
| --- | --- |
| `/dashboard` | today: people starting soon, queues, day-one readiness and the week ahead |
| `/calendar` | the month: first days, signing deadlines, check-ins that open or close, ends of probation and tasks due, each on its day; filter by kind (`?kinds=`), move by month (`?month=1405-08`), download the month as `.ics`. HR sees the organisation, a manager their team |
| `/new-hires`, `/new-hires/new` | the board by status with readiness; add one new hire, with the manager and the buddy chosen from the organisation's people by name |
| `/new-hires/import`, `/new-hires/import/[id]` | CSV import: a dry run checks every row and saves nothing, rejected rows come back as an error file, then the valid rows become drafts; the result page invites them all to the portal |
| `/new-hires/[id]/…` | one new hire's file, a tab per part of the journey (contract, documents, tasks, equipment, check-ins, probation); the personnel file as a ZIP |
| `/drafts`, `/tasks`, `/signatures` | drafts from Kadr, Fori and Niroo; my tasks; contracts waiting for my signature |
| `/probation`, `/probation/[id]` | probation reviews: the form, both decisions, then the outcome letter HR issues (published to the portal, its PDF in the personnel file) |
| `/bulk`, `/bulk/[id]` | bulk contract send for line staff: choose approved contracts, preview the whole list with every check, confirm it once, then the progress and each contract's result while the worker sends |
| `/templates`, `/templates/[id]`, `/templates/[id]/versions/[v]` | contract templates and their versions: any two versions compared clause by clause with the words marked (a Persian contract reads right to left on the English panel too), legal review, approval or send-back |
| `/letters` | welcome, probation-outcome and equipment letters: Resana's reviewed text, or the organisation's own wording after the same legal review |
| `/onboarding-templates` | checklists per role |
| `/reports`, `/reports/[name]` | seven reports, one page each, with filters and a CSV of what is shown; managers get the four about their team |
| `/settings/employer`, `…/signatories`, `…/documents`, `…/portal`, `…/webhooks` | settings, one page per area under a section menu (webhooks for owners and admins) |

The new-hire portal (`apps/portal`, under `/welcome`, phone first): the invitation (`/[code]`), consent,
offer, contract (read to the end, signed with a one-time code), profile, bank account, documents
(resumable uploads; a photo is shrunk on the phone to 2000 px on its longest side, JPEG 0.8, before
it is sent, a PDF never), equipment, first week, team, check-ins, the letters HR issued (welcome,
probation outcome) and "my data".

## Architecture

People operations and the new hire sign in through different clients. The portal shows the records that belong to the person who claimed the invitation. The API checks each action and stores files separately from the onboarding record. The journeys worker advances timers even when no browser is open.

```mermaid
flowchart LR
    HR["People operations"] --> Web["HR console"]
    Employee["New hire"] --> Portal["Welcome portal"]
    Web --> API["Pazira API and MCP"]
    Portal --> API
    Web --> Core["Resana Core"]
    Portal --> Core
    API --> PG[("PostgreSQL records and timers")]
    API --> Files[("Encrypted object storage")]
    PG --> Journeys["Journeys worker"]
    Journeys --> Bus["Kafka events"]
    Bus --> Journeys
    Journeys --> API
    API --> Core
    Core --> Mail["Private Mailpit in development"]
```

| App             | Stack                                                                                     | Image                               |
| --------------- | ----------------------------------------------------------------------------------------- | ----------------------------------- |
| `apps/web`      | HR panel — Next.js 16 (App Router, server components, RTL, fa/en, light/dark), `@resana/ui` | `ghcr.io/resana-ai/pazir/web`      |
| `apps/portal`   | new-hire portal under `/welcome` — Next.js 16, phone-first PWA, its own OIDC client         | `ghcr.io/resana-ai/pazir/portal`   |
| `apps/api`      | Python 3.14, FastAPI, SQLAlchemy 2.1, PostgreSQL 18 (RLS), MCP server, outbox, CronJobs     | `ghcr.io/resana-ai/pazir/api`      |
| `apps/journeys` | the durable journeys worker: timers, housekeeping, outbox relay, event consumers            | `ghcr.io/resana-ai/pazir/journeys` |

Documents and signed contracts live in S3 (object lock for signed copies). Decisions are recorded in
[docs/adr](docs/adr/README.md) — among them [journeys on PostgreSQL timers instead of Temporal](docs/adr/0009-journeys-on-postgres-timers.md),
[the signing ceremony](docs/adr/0010-signing-ceremony.md) and
[encrypted documents with named readers](docs/adr/0011-encrypted-documents-and-resumable-uploads.md).
The Kubernetes layout is in [docs/media/deployment.png](docs/media/deployment.png).

## Quick start

Use a disposable development host with Docker Compose supporting `--watch`, Make, Python 3.14 through uv, Node 24 and pnpm 12. Start from the repository root.

```bash
make install
make dev
```

`make install` installs the locked Python and JavaScript workspaces. `make dev` runs in the foreground. In a second terminal, wait for Core, the API and both web clients. Run the demo seed once on an empty development project.

```bash
curl -fsS http://localhost:8080/readyz
curl -fsS http://localhost:8000/readyz
curl -fsS http://localhost:3000/api/healthz
curl -fsS http://localhost:3002/welcome/api/healthz
make seed-demo
```

Open the [HR console](http://localhost:3000) and the [welcome portal](http://localhost:3002/welcome) in separate browser profiles. Follow [the two-account walkthrough](docs/from-source.md) to verify task ownership and review access. Keep the demonstration identities and documents inside the development stack.

`make dev` runs Resana Core next to Pazira (vendored in `platform/core`, ADR 0016): sign in on
Core's page at http://localhost:8080 as `<name>@pazira.localhost` with the password
`Pazira-Demo-Pass-2026`. Codes Core sends (e-mail and SMS) arrive in Mailpit at
http://localhost:8025. `make token WHO=sara` prints a token and the organisation's id for curl.

| Name      | Who                         | Sees                                                     |
| --------- | --------------------------- | -------------------------------------------------------- |
| `sara`    | people operations (HR), org admin | everything; named sensitive reader                 |
| `owner`   | organisation owner          | everything except document content                       |
| `ceo`     | signatory                   | contracts waiting for the employer's signature           |
| `karimi`  | manager                     | his team's new hires, tasks, check-ins, probation        |
| `javad`   | IT                          | IT tasks and equipment                                   |
| `lawyer`  | legal reviewer              | contract template versions and letters to approve        |
| `niloofar`, `ali`, `samaneh`, `omid`, `nazanin` | new hires (portal, `/welcome`) | their own file       |

To run individual processes against provisioned dependencies, use `make install`, then `uv run python -m pazira_api`,
`uv run python -m pazira_journeys`, `pnpm --filter web dev` and `pnpm --filter portal dev`.

## On Resana Core v2

Pazira runs on Resana Core v2: Core is its identity provider and brings organisations, consent,
notifications, files, PDFs, billing, the audit log and the AI layer. Pazira's side of that is one
file, [`deploy/resana/product.yaml`](deploy/resana/product.yaml) (OAuth clients, scopes, plans,
notification copy and the class of every MCP tool), which Core loads; there is no start-up
registration. Locally `make dev` runs the vendored Core in `platform/core`; the tests start the same
Core in a container ([ADR 0016](docs/adr/0016-run-on-the-vendored-real-core.md)).

- **Hires.** A hiring product (Kadr, Fori, Niroo) records its hire in Core (`PUT /hires/{ref_id}`)
  with the person's agreement for Pazira to read it. Core announces `core.hire.recorded`; Pazira
  reads the record and makes a draft for HR to confirm
  ([ADR 0017](docs/adr/0017-drafts-from-core-hire-records.md)).
- **Ask Pazira.** New hires ask in Persian or English and get answers from the company handbook,
  with the articles they came from. Pazira keeps the handbook and asks Core's AI layer to rank it
  (`/ai/rerank`) and to run the prompt that writes the answer (`/ai/chat/completions`); with no model
  the portal shows the closest passages. HR also gets an AI draft of a welcome message and first
  week.
- **Agents.** The copilot acts in Pazira through the [MCP tools](docs/agent-actions.md). Core calls them with a token
  for the person and the agent, and an `outward` tool waits for the person's approval in Core's
  inbox. Every screen has a command menu behind ⌘K / Ctrl+K that jumps to any page.
- **The first week in a calendar.** With `PAZIRA_CALENDAR_INVITES` every item of a published first
  week becomes an event in Core's calendar, and Core mails each attendee the invitation, updates and
  cancellations.

### What needs which Core

Everything above runs on Core v2. Four things only the previous Core (`kadr_platform`) offered stay
in the code behind settings that are off; Pazira starts and its tests pass without them
([ADR 0019](docs/adr/0019-features-that-need-the-previous-core.md), what Core v2 would have to offer
for them to go: [integration requests](docs/integration-requests.md)).

| Feature | Setting | Needs |
| --- | --- | --- |
| Drafts from `kadr.candidate.hired`, `niroo.candidate.status_changed`, `fori.candidate.hired` | `PAZIRA_LEGACY_HIRE_EVENTS` (API) | the previous Core, where each hiring product publishes its own event |
| The welcome letter from the company's own Google mailbox | `PAZIRA_LEGACY_MAILBOX` (API) | the previous Core's integrations hub |
| The browser overlay reading a new hire's form in full | `PAZIRA_LEGACY_COMPANION` (API) | the previous Core's browser companion |
| Settings → Browser companion, the company's brand colors in the web app | `PAZIRA_LEGACY_CORE` (web) | the previous Core's `/companion` and `/public/orgs/{id}/appearance` |
| The Copilot's briefing on the dashboard | `RESANA_COPILOT_URL` without `RESANA_HIRE_COPILOT_URL` (web) | the previous Core's copilot hub |

The Copilot dock and the AI parts of a page work on Core v2: production Compose and the chart set
`RESANA_COPILOT_URL` from Core's public address. Unset, they do not render and the pages work without them.

## Configuration

Every API setting is an environment variable (`.env.example` lists them all; secrets come from
Vault in staging and production).

<!-- config:start -->
| Variable | Default | Meaning |
|---|---|---|
| `PAZIRA_ENV` | `'dev'` | stricter checks in staging and prod |
| `PAZIRA_ROOT_PATH` | `'/api'` | HTTPRoute rewrites /api → / |
| `PAZIRA_PUBLIC_URL` | `'https://pazira.resana.ai'` | links in messages and events |
| `PAZIRA_DATABASE_URL` | `required` | postgresql+asyncpg://… |
| `PAZIRA_DB_POOL_SIZE` | `Field(default=10, ge=1, le=100)` | of one process: (pool + overflow) x processes stays below the database's max_connections |
| `PAZIRA_DB_MAX_OVERFLOW` | `Field(default=5, ge=0, le=100)` |  |
| `PAZIRA_TEMPLATE_APPROVALS_REQUIRED` | `Field(default=2, ge=1, le=2)` | Legal reviewers required on a new contract template submission (1 or 2) |
| `PAZIRA_REDIS_URL` | `None` | Valkey; idempotency keys, caches, short-lived state |
| `PAZIRA_KAFKA_BOOTSTRAP` | `None` | None disables the outbox relay and consumers (local runs) |
| `PAZIRA_OIDC_ISSUER` | `required` | Resana identity ("Sign in with Resana") |
| `PAZIRA_OIDC_JWKS_URL` | `required` | signing keys of the identity provider |
| `PAZIRA_OIDC_AUDIENCE` | `'pazira'` | expected `aud` of access tokens |
| `PAZIRA_PLATFORM_API_URL` | `'https://api.resana.ai/platform/v1'` | Core Platform API |
| `PAZIRA_PLATFORM_TOKEN_URL` | `None` | client-credentials token endpoint of identity |
| `PAZIRA_PLATFORM_CLIENT_ID` | `'pazira-api'` | service client of deploy/resana/product.yaml |
| `PAZIRA_PLATFORM_CLIENT_SECRET` | `''` | from Vault |
| `PAZIRA_PLATFORM_TIMEOUT_SECONDS` | `5.0` | per call to Core |
| `PAZIRA_PLATFORM_DOCUMENT_TIMEOUT_SECONDS` | `30.0` | Core's document work takes seconds: a PDF rendered in a headless browser, a scan read by OCR |
| `PAZIRA_PLATFORM_AI_TIMEOUT_SECONDS` | `60.0` | model calls through Core's AI layer |
| `PAZIRA_VAGHT_API_URL` | `None` | optional trusted Vaght API origin for agenda links |
| `PAZIRA_CALENDAR_INVITES` | `False` | the first week as events in Core's calendar, with invitations |
| `PAZIRA_LEGACY_HIRE_EVENTS` | `False` | drafts from kadr.*, niroo.* and fori.* hire events |
| `PAZIRA_LEGACY_MAILBOX` | `False` | welcome letter from the company's own mailbox |
| `PAZIRA_LEGACY_COMPANION` | `False` | the browser overlay may read a new hire's form in full |
| `PAZIRA_SECRET_KEY` | `required` | HMAC contact keys and field encryption (Vault in staging/prod) |
| `PAZIRA_OTEL_ENDPOINT` | `None` | OTLP/HTTP, e.g. http://otel-collector:4318 |
| `PAZIRA_LOG_LEVEL` | `'INFO'` | DEBUG, INFO, WARNING, ERROR |
| `PAZIRA_CORS_ORIGINS` | `[]` | browsers call the API through the web BFF, so usually empty |
| `PAZIRA_MCP_ALLOWED_HOSTS` | `['pazira.resana.ai', 'pazira-api.pazira.svc', 'pazira-api.pazira.svc:8000', 'localhost', 'localhost:8000', 'api:8000', 'test']` | Host headers the MCP endpoint accepts (DNS-rebinding protection) |
| `PAZIRA_AUTHZ_CACHE_SECONDS` | `60` | cache of Core authorisation answers |
| `PAZIRA_PORTAL_URL` | `'https://pazira.resana.ai/welcome'` | new-hire portal |
| `PAZIRA_WEB_URL` | `'https://pazira.resana.ai'` | HR panel (links in messages) |
| `PAZIRA_S3_ENDPOINT` | `None` | MinIO or the in-country S3; None = AWS default |
| `PAZIRA_S3_REGION` | `'ir-thr-1'` |  |
| `PAZIRA_S3_BUCKET` | `'pazira'` |  |
| `PAZIRA_S3_ACCESS_KEY` | `''` | from Vault |
| `PAZIRA_S3_SECRET_KEY` | `''` | from Vault |
| `PAZIRA_S3_OBJECT_LOCK` | `True` | WORM retention for signed contracts (needs a lock-enabled bucket) |
| `PAZIRA_FILE_LINK_SECONDS` | `60` | lifetime of a document view link |
| `PAZIRA_OTP_TTL_SECONDS` | `300` | signing code lifetime (5 minutes) |
| `PAZIRA_OTP_MAX_ATTEMPTS` | `5` | wrong codes before a challenge locks |
| `PAZIRA_UPLOAD_MAX_BYTES` | `10 * 1024 * 1024` | per document |
| `PAZIRA_UPLOAD_CHUNK_BYTES` | `1024 * 1024` | resumable upload chunk |
| `PAZIRA_JOURNEYS_POLL_SECONDS` | `5.0` | how often the journeys worker looks for due timers |
<!-- config:end -->

## API, MCP and events

### Personal signature queue

The **Waiting for my signature** link and dashboard count appear for a person with the Core `pazira_signatory` relation, the `pazira.contracts:read` scope and an active Pazira signatory record in the selected organization. A record remains valid through its final day in Tehran. Managers and HR staff need the same authority to see their own signature queue.

`GET /v1/me` returns `can_view_signatures` separately from the Core relations. Use it to decide whether to load the counter. `GET /v1/signatures/pending` checks permission again and refuses agent sessions. If the link is missing, check the selected organization, the role and the record's expiry with an administrator.

### Finding probation reviews

In **Probation**, search for a colleague by name, position or department and narrow the list by status and deadline. “Due by today” includes overdue reviews. The seven-day and thirty-day filters include earlier deadlines. The earliest deadlines appear first. The queue shows 20 records per page. Managers can search only their team. HR can search the organization. Evaluation forms and decision notes are excluded from search.

The API route `GET /v1/probation-reviews` and the `list_probation_reviews` tool accept `q` (up to 120 characters), `status` and `due_within_days`. Without an offset the API continues to use `next_cursor`, as does the tool. Request `offset=0&limit=20` on the API to sort by due date and stable review ID and receive the filtered `total`. Increase the offset by the page size for the next page. Use one paging method per request. The review summary includes `hire_name` where available. On `GET /v1/tasks`, use `include_total=true` for the full authorized count.

The filter text appears in the browser URL. Clear it before sharing the link if it contains a person's name.

### Service contracts

- The public ingress serves REST at `/api/v1`, Swagger at `/api/docs` and ReDoc at `/api/redoc`. Direct API requests use `/v1`.
  [`apps/api/openapi.json`](apps/api/openapi.json) is attached to every release. Errors are
  RFC 9457 problems, lists use cursor pagination, every effectful POST takes `Idempotency-Key`,
  versioned resources take `If-Match` (412 stale, 428 missing), the organisation comes from
  `X-Resana-Org`, scopes are `pazira.<resource>:<read|write>`.
- The ingress serves MCP at `/api/mcp` over Streamable HTTP. Core’s gateway exposes these as `pazira.<tool>`. The table lists selected actions from the [full catalogue](docs/agent-actions.md).

| Tool                          | Authority  | Scope                     | What it does                                                         |
| ----------------------------- | ---------- | ------------------------- | -------------------------------------------------------------------- |
| `start_onboarding`            | `write`    | `pazira.new_hires:write`  | a draft new hire for HR to confirm (nobody is messaged before that)  |
| `get_onboarding_status`       | `read`     | `pazira.new_hires:read`   | status, readiness and gaps of one or many new hires                  |
| `send_contract_for_signature` | `outward`  | `pazira.contracts:write`  | sends an approved contract — `pending_approval` per Core's policy    |
| `complete_probation_review`   | `critical` | `pazira.probation:write`  | always `requires_human`; a person confirms with a token              |
| `list_onboarding_tasks`       | `read`     | `pazira.tasks:read`       | the caller's tasks or one new hire's                                 |
| `ask_handbook`                | `read`     | `pazira.settings:read`    | Ask Pazira's answer from the company handbook, with its sources     |
| `complete_onboarding_task`    | `write`    | `pazira.tasks:write`      | closes a task the caller owns                                        |
| `list_drafts`                 | `read`     | `pazira.new_hires:read`   | drafts from Kadr, Niroo, Fori or an agent that wait for HR           |
| `list_contracts`              | `read`     | `pazira.contracts:read`   | statuses, dates and deadlines; never the text or an amount           |
| `list_documents`              | `read`     | `pazira.documents:read`   | what one new hire was asked for and where each document stands       |
| `list_probation_reviews`      | `read`     | `pazira.probation:read`   | reviews by name, position or department, status and due date         |
| `list_check_ins`              | `read`     | `pazira.checkins:read`    | who was asked at 30, 60 and 90 days and who answered; never answers  |
| `get_first_week_plan`         | `read`     | `pazira.tasks:read`       | the first-week items of one new hire and whether they are published  |
| `list_equipment`              | `read`     | `pazira.tasks:read`       | planned, ready and handed-over items of one new hire                 |
| `list_onboarding_templates`   | `read`     | `pazira.tasks:read`       | the templates `start_onboarding` can start from                      |
| `draft_onboarding_plan`      | `read`     | `pazira.tasks:read`       | preview roles, dependencies and due dates before creating a hire    |
| `get_onboarding_report`       | `read`     | `pazira.reports:read`     | one of the seven reports; managers get the four about their team     |
| `list_handbook_articles`      | `read`     | `pazira.settings:read`    | the handbook `ask_handbook` answers from                             |
| `get_calendar`                | `read`     | `pazira.new_hires:read`   | what happens on which day in a window of up to 62 days               |
| `add_onboarding_task`         | `write`    | `pazira.tasks:write`      | an extra task for one new hire (HR or the manager)                   |
| `update_onboarding_task`      | `write`    | `pazira.tasks:write`      | hands a task over, moves its due date or adds a note                 |
| `plan_equipment`              | `write`    | `pazira.tasks:write`      | plans a laptop, phone, SIM, access card or uniform                   |
| `add_first_week_item`         | `write`    | `pazira.tasks:write`      | adds an item or the default first day; nothing is shown yet          |
| `save_handbook_article`       | `write`    | `pazira.settings:write`   | writes a handbook article (HR)                                       |
| `publish_first_week_plan`     | `outward`  | `pazira.tasks:write`      | shows the plan and sends the invitations — `pending_approval` first  |
| `request_document`            | `outward`  | `pazira.documents:write`  | asks the new hire for a document — `pending_approval` first          |
| `remind_check_in`             | `outward`  | `pazira.checkins:write`   | reminds the people who have not answered — `pending_approval` first  |

  The other tools follow the actions of the pages, from `update_new_hire` to `set_portal_welcome`:
  [`docs/agent-actions.md`](docs/agent-actions.md) lists every tool with its class, the page
  actions behind it and why some have none. `open_person_step` returns the page for what only a
  person does. `python scripts/agent_actions.py` writes the list and the manifest's `tools`.

- Events: CloudEvents through a transactional outbox, ids only in the payload; JSON Schemas of
  the whole CloudEvent in [`contracts/events/`](contracts/events), checked against real events.

| Published                     | When                                                        |
| ----------------------------- | ----------------------------------------------------------- |
| `pazira.offer.accepted`       | the new hire accepted a stand-alone offer                   |
| `pazira.contract.signed`      | both sides signed (or a wet-ink copy was recorded)          |
| `pazira.task.assigned`        | a task became active for someone                            |
| `pazira.onboarding.completed` | every required task and document is done                    |
| `pazira.probation.ended`      | a probation decision was recorded (confirm or not)          |
| `pazira.new_hire.withdrawn`   | the person withdrew, declined or did not show up            |

| Consumed                                                         | What Pazira does                                                  |
| ---------------------------------------------------------------- | ----------------------------------------------------------------- |
| `core.hire.recorded` (Kadr, Fori or Niroo recorded a hire in Core) | reads it under the person's grant; a draft new hire for HR to confirm |
| `vaght.booking.created`, `vaght.booking.rescheduled`, `vaght.booking.cancelled` | synchronises an explicitly linked first-week meeting via [Vaght](docs/sandbox-checks.md#first-week-meetings-with-vaght) |
| `core.member.removed`                                            | hands the person's tasks back to HR; warns about signatories     |
| `core.dsr.requested`, `core.user.deleted`, `core.consent.revoked` | export or erasure with legal hold; reported back to Core         |
| `core.file.scanned`, `core.document.rendered`, `core.document.parsed` | completes uploads, PDF renders and extraction                |
| `core.reference.released`, `core.entitlement.changed`, `core.message.failed` | labour-law parameters, plans, fallback channels   |

## Tests

```bash
make test          # unit + integration (Testcontainers, PostgreSQL 18, RLS on) + contract
make e2e           # Playwright + axe: HR panel in fa/en, desktop and mobile; the portal on a phone
make lint          # ruff, mypy --strict, ESLint, tsc, Prettier
```

The API suite has about 250 tests (coverage gate 85%), including the whole journey from a new hire to a
signed contract, RLS isolation, idempotent replays, the DSR export and erasure and the journeys worker.
The integration tests run against real dependencies in containers: PostgreSQL 18 and the vendored
Resana Core with its sign-up, OAuth clients, agent tokens and approvals, files, PDF rendering and
calendar invitations. The unit tests that stand in for a Core feature the vendored Core lacks (the
previous Core's mailbox and the model behind the copilot) say so in their file docstring. The contract
tests check that every POST documents `Idempotency-Key`, every conditional write documents 412/428
and every list is cursor-paginated; Schemathesis fuzzes the running stack in CI.

Both Next.js apps have Vitest suites (gate 80%) with almost no mocks: components render with Next's
own router context, the real toaster and the real messages, and take their server actions as props
(each page binds its own), so a test hands in an action that answers as the API would; the proxy,
page loaders and OIDC helpers run under Next's server build. The route handlers of the previous Core's features (`/api/companion`, `/api/copilot`) and of the calendar feed are tested with Next's request context stood in, because a handler cannot run outside a request; three component tests (team calendar, command palette, ask Pazira) still stand in for the router, `window.open` or the action they are given. Whatever talks to the API or to Core
runs in Playwright against the compose stack, signing in at Core's own page: sign-in and sign-out at
Resana, every screen in Persian on a desktop and a phone and in English on a desktop, each page
checked with axe (WCAG 2.2 AA). Flows that change the demo data (an import, a bulk send, a legal
approval, a probation letter) run once, in Persian on the desktop, and the demo project produces the
screenshots and GIFs above (`make media`).

## Deploy

Every merge to `main` updates a release-please PR; merging it publishes signed multi-arch images
(`api`, `journeys`, `web`, `portal`; SBOM, SLSA provenance, cosign) to GHCR and the Helm chart to
`oci://ghcr.io/resana-ai/charts/pazira`, then opens a staging PR in `resana-ai/gitops`. Production is
promoted with the `promote` workflow and rolls out as an Argo Rollouts canary guarded by the SLOs.
The chart is in [`deploy/helm/pazira`](deploy/helm/pazira): four components (the portal routed at
`/welcome`, the journeys worker scaled by KEDA on CPU, working hours and due timers), eight CronJobs for the
background jobs of the product doc, NetworkPolicies per component and S3 egress.

## Observability

OpenTelemetry traces (OTLP/HTTP), JSON logs with `trace_id` and no personal data, Prometheus RED
metrics plus the journeys worker's `pazira_journey_*` metrics, a Grafana dashboard in
`deploy/helm/pazira/dashboards/` and SLOs as code (Sloth) whose alerts link to
[runbooks](docs/runbooks/README.md).

## Security and privacy

Threat model: [docs/threat-model.md](docs/threat-model.md). Tenant isolation with PostgreSQL
Row-Level Security, tokens only on the server (both apps are BFFs), sensitive fields and files
encrypted per organisation, named readers for identity documents, step-up codes for signatures,
agents never sign or decide, signed images verified at admission, secrets from Vault. Report
vulnerabilities privately (see `SECURITY.md` in `resana-ai/.github`).

## Left to do

- Bulk sends have no list page: the API has no endpoint that lists batches, so a batch is reached
  from the preview (its URL can be kept and shared).
- The portal has no page for the letters a new hire received, although `GET /v1/portal/letters`
  exists; they arrive by email and are in the personnel file.
- The CSV import maps columns by their Persian or English header only (the sample file shows them),
  up to 500 rows and 2 MB a file.
- Photos are shrunk when the phone's browser can decode them (JPEG, PNG); HEIC is not accepted by
  the portal at all yet.
- The version comparison is word by word, so punctuation stuck to a word marks the whole word.
- In `@resana/ui`: `Progress` gives its bar no accessible name (the bulk send page uses
  `ProgressRing` instead) and the toast region is labelled "Notifications (F8)" in English. Both
  belong upstream.
- KEDA's due-timer trigger reads the worker's gauge from Prometheus; where KEDA cannot reach
  Prometheus, set `components.journeys.keda.dueTimers.enabled=false` ([ADR 0015](docs/adr/0015-keda-on-due-journey-timers.md)).

## Roadmap (after the MVP)

Stubbed or planned, from the product doc §3 "after MVP": e-signature through Separ (the portal
already shows the button when Separ is enabled), bulk onboarding imports beyond 500 rows, AI-written
first-week plans and probation summaries (behind the AI review policy), payroll export to
Hesabdar, re-onboarding of returning employees and more letter templates (employment
certificate, salary certificate).

## Contributing

Conventional Commits (`feat(api): …`), squash merge, one approval (two for `deploy/`). Run
`pre-commit install` once. See the pull request template for the checklist.

## License

Proprietary © Resana AI. `packages/ui` and `deploy/helm/resana-service` are Apache-2.0.
