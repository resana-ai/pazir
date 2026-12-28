# 3. TypeScript 7 for the apps, TypeScript 6.0 only inside lint and codegen tools

- Status: accepted
- Date: 2026-10-22

## Context

The apps type-check and build with TypeScript 7 (the native compiler). `typescript-eslint` 8 and
`openapi-typescript` 7 still load the classic TypeScript JavaScript API, which TypeScript 7 no longer
ships, and pnpm `overrides` cannot change what a peer dependency resolves to.

## Decision

`.pnpmfile.cjs` rewrites only those packages (`@typescript-eslint/*`, `typescript-eslint`,
`ts-api-utils`, `openapi-typescript`) to depend on a private `typescript@6.0.3`. Everything else,
including `tsc --noEmit` and `next build`, uses TypeScript 7.

## Consequences

Lint and API type generation work today; the hook is deleted once those tools support TypeScript 7
(Renovate will surface the releases). The hook is part of the Docker build context.
