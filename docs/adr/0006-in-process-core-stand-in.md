# 6. An in-process stand-in for Resana Core in dev, compose and tests

- Status: superseded by [0016](0016-run-on-the-vendored-real-core.md)
- Date: 2026-10-22

## Context

The product depends on Core's Platform API (`/platform/v1`: authorisation, users, OTP,
notifications, files, documents, grants, DSR, entitlements, usage, policies, approvals). The
handbook's compose file mocks it with Prism from a published `platform-v1.yaml`, which is not
available yet, and Prism cannot answer stateful questions such as "is this user an admin of this
organisation?".

## Decision

`pazira_api.platform` defines a `Platform` protocol with two implementations:

- `HttpPlatform` — the real client (client-credentials token, timeouts, short authorisation cache).
- `FakePlatform` — deterministic, in-process, with demo personas (`admin`, `member`, …) and a call
  log that tests assert on. It is selected with `PAZIRA_PLATFORM_MODE=fake`, which settings refuse
  outside `dev` and `test`.

## Consequences

`make dev` works offline and e2e tests are deterministic. Contract drift against the real Core is
covered by the `HttpPlatform` unit tests (respx) and by staging.
