# 5. The session gate lives in `src/proxy.ts`; the browser never sees a token

- Status: accepted
- Date: 2026-10-22

## Context

Next.js 16 renamed middleware to `proxy.ts`, and only detects it next to `app/` (here `src/`).
"Sign in with Resana" is OIDC; the handbook (§7.7) wants a BFF so tokens never reach JavaScript.

## Decision

- `src/proxy.ts` runs next-intl routing and redirects requests for protected paths without a session
  cookie to `/api/auth/login?returnTo=…`.
- Route handlers under `src/app/api/auth/` run Authorization Code + PKCE on the server; the access
  token is kept in an `httpOnly`, `SameSite=Lax` cookie and forwarded by the server-only API client
  with `X-Resana-Org` and `Accept-Language`.
- Pages still call the API, which re-checks scopes and relations; the proxy is a convenience, not
  the authorisation boundary.

## Consequences

No token in the browser, no CORS for the API, and one place to change the protected paths.
