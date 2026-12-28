# 19. What only the previous Core offered is off by default; the rest runs on Core v2

- Status: accepted
- Date: 2026-12-17

## Context

Two lines of work met in Pazira. One moved it onto Resana Core v2 ([0016](0016-run-on-the-vendored-real-core.md),
[0017](0017-drafts-from-core-hire-records.md)); the other added product features while the previous
Core (`kadr_platform`) was the only Core: Ask Pazira, welcome kits, the team calendar, 22 more MCP
tools, the first week in the company's calendar, the company's brand colors and a browser companion.
Core v2 serves some of what those features asked of the previous Core in another shape, and some not
at all.

## Decision

Every feature runs on Core v2 where Core v2 has a route for it, with the same behaviour for the
person. What has no route there stays in the code, behind a setting that is off by default, so
Pazira starts and passes its tests without it.

| Feature                                                                          | On Core v2                                                                                                                                                                                                                                                                                          | Setting                                                            |
| -------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------ |
| Hires from Kadr, Fori and Niroo                                                  | `core.hire.recorded`, then `GET /products/{product}/hires/{ref_id}` under the person's grant ([0017](0017-drafts-from-core-hire-records.md))                                                                                                                                                        | none: always on                                                    |
| Ask Pazira, `ask_handbook`                                                       | Pazira keeps the handbook in its own database and ranks it with Core's `/ai/rerank` (embeddings when a model answers, BM25 otherwise; Pazira ranks it itself when Core is down); the answer comes from the prompt `prompts/pazira/handbook_answer`, registered at start-up with `PUT /ai/prompts/…` | none: always on; no model, no answer, the closest passages instead |
| Welcome kits                                                                     | the prompt `prompts/pazira/welcome_kit` through `/ai/chat/completions`                                                                                                                                                                                                                              | none                                                               |
| MCP tools                                                                        | declared with their class in the manifest; an outward tool waits for the person's approval in Core ([`tests/unit/test_manifest_tools.py`](../../apps/api/tests/unit/test_manifest_tools.py))                                                                                                        | none                                                               |
| The first week in a calendar                                                     | events in Core's calendar (`POST /connectors/calendar/create_event`), keyed on the agenda item, with Core's invitations                                                                                                                                                                             | `PAZIRA_CALENDAR_INVITES` (off: more mail than the single notice)  |
| `kadr.candidate.hired`, `niroo.candidate.status_changed`, `fori.candidate.hired` | none: Pazira builds on no hiring product's own events                                                                                                                                                                                                                                               | `PAZIRA_LEGACY_HIRE_EVENTS`                                        |
| Welcome letter from the company's own Google mailbox                             | none: Core v2 has no integrations hub                                                                                                                                                                                                                                                               | `PAZIRA_LEGACY_MAILBOX`                                            |
| The browser overlay reading a new hire's form in full (`get_new_hire_form`)      | none: no agent is the overlay                                                                                                                                                                                                                                                                       | `PAZIRA_LEGACY_COMPANION`                                          |
| Settings → Browser companion, `/api/companion/*`                                 | none: no `/companion` routes                                                                                                                                                                                                                                                                        | `PAZIRA_LEGACY_CORE` (web)                                         |
| The company's brand colors in the web app                                        | none: no `/public/orgs/{id}/appearance`                                                                                                                                                                                                                                                             | `PAZIRA_LEGACY_CORE` (web)                                         |
| The Copilot dock, AI reads and the briefing (`/api/copilot/*`)                   | none: they call the previous Core's copilot hub                                                                                                                                                                                                                                                     | `RESANA_COPILOT_URL` (unset: nothing renders)                      |

A deployment on the previous Core sets the settings it needs and registers its own manifest with
that Core; nothing on Core v2 reads them.

The previous Core's registration at start-up (`core_registration.py`, `PAZIRA_CORE_REGISTER`,
`PAZIRA_GATEWAY_BASE_URL`), the vector-store calls and the in-process `FakePlatform` are gone: Core
v2 has no use for the first two, and [0016](0016-run-on-the-vendored-real-core.md) retired the
third. The `ecosystem/` bundle is gone with them ([0018](0018-resana-hire-stack.md)).

## Consequences

- The features that need the previous Core are tested as far as they can be without it: the requests
  they send against a mock transport (`tests/unit/test_platform_legacy.py`), the events they read
  against Core v2's own hire records. A deployment that turns them on is the test of the rest.
- What Core v2 lacks is written down in [`docs/integration-requests.md`](../integration-requests.md),
  so that Core can offer it and the settings can go.
- Pazira calls `/ai/rerank` for each question to Ask Pazira with up to 100 articles of at most 1,500
  characters. When a model embeds them that costs tokens on the organisation's AI budget (402
  `ai_budget_exceeded` makes Pazira rank the articles itself instead).
