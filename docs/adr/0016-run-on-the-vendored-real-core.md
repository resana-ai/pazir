# 16. Pazira runs on the vendored, real Resana Core; no stand-ins

- Status: accepted
- Date: 2026-12-09
- Supersedes: [0006](0006-in-process-core-stand-in.md)

## Context

ADR 0006 gave Pazira an in-process `FakePlatform` with demo personas, a fake PDF renderer and a
mock OAuth server in compose, because Resana Core could not run next to a product. Core can now
run that way, and the stand-ins hid real disagreements. Running on real Core found these:

- a message to several people shared one idempotency key, so only the first person got it;
- Core sends e-mail notifications as Core, not as the product, so their failures never reach
  Pazira (reported to Core);
- a new hire's notifications need the organisation in `X-Resana-Org` (reported to Core);
- erasure arrives as several events (`core.consent.revoked`, `core.member.removed`,
  `core.user.deleted`, `core.dsr.requested`), not as one;
- strict TLS on webhook delivery needs a certificate with key identifiers.

## Decision

Pazira runs on Resana Core itself, vendored unchanged in `platform/core`. `VENDOR.json` names the
Core commit. Nothing stands in for Core in any test, environment or demo.

- **Integration tests** start Core from `platform/core` in a container, with Postgres, Redpanda,
  MinIO, Mailpit and ClamAV (`apps/api/tests/realcore.py`). People sign up and sign in on Core's
  pages with codes read from Mailpit. Pazira consumes Core's events from Redpanda, and every
  Platform API call is a real HTTP call.
- **Compose** includes Core's compose services (`core`, `core-migrate`, `core-worker`,
  `core-scheduler`, `core-agents`) with Pazira's manifest (`deploy/resana/product.yaml`) mounted
  for Core to load. The apps sign people in at Core's public issuer (`OIDC_ISSUER`) and reach Core
  on the compose network for discovery and the token exchange (`OIDC_INTERNAL_URL`, Core's
  `CORE_INTERNAL_URL`).
- **Demo data** comes from `scripts/seed_demo.py` (ADR 0014). End-to-end tests sign in with the
  seeded people through Core's pages and read the codes Core texts them from Mailpit.
- **Unit tests** cover code that needs neither Core nor the API (rules, dates, text, schemas).
  Code that talks to Core is tested against Core.
- `PAZIRA_PLATFORM_MODE`, `PAZIRA_STORAGE_MODE`, the fake platform, the personas, the fake PDF
  renderer, the dev OAuth server and the in-process `seed.py` are gone.

## Consequences

- Each bug that the fakes hid now fails a test.
- The suite needs Docker, and builds the Core image once per Core version, tagged with the hash
  of the vendored copy.
- Upgrading Core means re-vendoring it (`scripts/vendor.py` in resana-core) and running the
  suite.
- Workarounds for Core are reported to Core and removed once Core fixes them. Pazira does not
  carry a fork of Core's behaviour.
