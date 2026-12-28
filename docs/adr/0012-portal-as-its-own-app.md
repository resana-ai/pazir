# 12. The new-hire portal is its own Next.js app under /welcome

- Status: accepted
- Date: 2026-10-22

## Context

The HR panel and the new-hire portal serve different people with different risks: a member of the
organisation versus someone who is not an employee yet, signing in on a phone from an SMS link.

## Decision

`apps/portal` is a separate Next.js app (image `portal`) served at `/welcome` on the product host:

- its own OIDC client (`pazira-portal`, public, PKCE) with portal scopes only
  (`pazira.portal:read/write`), and a session cookie scoped to `/welcome`, so the two sessions never
  mix;
- a 15-minute sliding idle limit, `Clear-Site-Data` on sign-out, `Cache-Control: no-store` and a
  strict CSP without third-party scripts;
- phone-first layout (`MobileShell`), installable manifest, resumable uploads.

## Consequences

Two Next.js deployments to run (both stateless, HPA on CPU). Shared UI comes from `@resana/ui`; the
small amount of duplicated BFF code (OIDC, API client) is covered by each app's tests.
