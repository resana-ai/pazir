# 2. Vendor `@resana/ui` and `resana-service` until they are published

- Status: accepted
- Date: 2026-10-22

## Context

The handbook (§5, §8, §11) says shared code is never copied between products: the design system is
the `@resana/ui` package and every chart builds on the `resana-service` library chart. Neither is
published yet to GitHub Packages or `oci://ghcr.io/resana-ai/charts`, and each product repository
must build on its own in CI.

## Decision

Each product carries an **unchanged** copy:

- `packages/ui` — `@resana/ui` 3.0.0, consumed as `"@resana/ui": "workspace:*"`.
- `deploy/helm/resana-service` — the library chart 3.0.0, consumed with
  `repository: file://../resana-service`.

Both have a `VENDOR.json` with the version; `@resana/ui` also records a SHA-256 of its tree and CI
runs `node packages/ui/scripts/vendor-hash.mjs --check`, so a local edit fails the build. Changes are
made upstream and re-vendored into every product at once. Renovate ignores both paths.

## Consequences

Products stay identical in look and runtime policy, and builds need no private registry. When the
packages are published, the copies are replaced by a registry dependency without code changes
(imports already use the package entry points).
