# 13. PDFs are rendered by Core's document service

- Status: accepted
- Date: 2026-10-22

## Context

Contracts, certificates, offer letters and probation letters need right-to-left Persian PDFs with
embedded fonts and selectable text. Every product rendering its own PDFs would duplicate fonts,
shaping and a headless browser.

## Decision

Pazira renders HTML from approved template versions (variables escaped, numbers and dates in
Persian) and asks Core (`POST /platform/v1/documents/render`) for the PDF. The request is queued in
the database; the journeys worker retries failed renders with back-off and the API answers
`pdf_status: pending` until the hash exists. In dev and tests the in-process stand-in
(ADR 0006) returns a small valid PDF so hashes and signatures work end to end.

## Consequences

Contract sending waits for the render (seconds); a Core outage delays sending but never loses it.
