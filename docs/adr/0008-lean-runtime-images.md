# 8. Lean runtime images

- Status: accepted
- Date: 2026-10-22

## Context

The handbook's budgets are api < 200 MB and web < 180 MB (§10.3). `fastapi[standard]` pulls the
FastAPI CLI and cloud tooling (Typer, Rich, Sentry SDK, file watchers), and the OTLP meta-package
pulls gRPC.

## Decision

The API depends on `fastapi`, `uvicorn` with `uvloop` and `httptools`, and exports traces with
OTLP over HTTP (`opentelemetry-exporter-otlp-proto-http`, port 4318). Next.js builds in standalone
mode and the runtime stage copies only the traced output. CI fails an image over its compressed
budget and reports growth.

## Consequences

Smaller, faster-to-pull images with fewer CVEs to track; the collector must accept OTLP/HTTP.
