# 9. Journeys run on durable PostgreSQL timers, not Temporal

- Status: accepted
- Date: 2026-10-22

## Context

The engineering handbook's matrix puts long-running workflows on Temporal. Pazira's
`OnboardingJourney` lives for months per new hire (welcome messages, task reminders and escalations,
document reminders, the day-one readiness digest, check-ins on days 30/60/90, probation alerts and
the end-of-probation escalation) and must survive restarts, redeploys and a changed start date.
A Temporal cluster is not available to products yet: running one per product would add a stateful
service, its own database and an operator to every environment, for a workload of a few thousand
timers per organisation per year.

## Decision

`pazira-journeys` is a plain worker with the semantics we need from a workflow engine:

- **Durable timers.** Every future step is a `journey_timers` row (`kind`, `due_at`, payload, a
  unique `key` per hire and step). The API plans them inside the same transaction as the change
  that caused them, so a timer exists if and only if the change committed.
- **Exactly-once effects.** The worker claims due rows with `FOR UPDATE SKIP LOCKED` (any number
  of replicas), runs each one inside a savepoint and marks it `fired` in the same transaction.
  Notifications carry an idempotency key per timer, so a retry never sends twice.
- **Retries with back-off.** A failing step is retried after 2, 4, 8, 16 minutes and marked
  `failed` after five attempts; `failed` timers show in `/metrics` and in the ops endpoints.
- **Replanning instead of signals.** When a start date, a task or a document changes,
  `lifecycle.replan` cancels the hire's future timers and plans them again from the current state;
  the plan is a pure function (`domain/journey.py`) covered by unit tests.
- **Housekeeping** (PDF renders still to do, confirmed bulk sends, exports) and the outbox relay
  and event consumers run as loops of the same process, each with its own failure counter.

## Consequences

- One fewer stateful system to run; the journey is inspectable with SQL and repairable through
  `POST /v1/ops/journeys/{id}/repair`.
- No workflow history or replay UI; the audit log and the timer table are the history.
- KEDA scales the worker on CPU, on working hours and on the number of due timers; the product
  chart renders that ScaledObject itself until the library chart has such a trigger (ADR 0015).
- If Temporal becomes a platform service, each timer kind maps to a workflow activity and
  `replan` to a signal; the plan function stays as it is.
