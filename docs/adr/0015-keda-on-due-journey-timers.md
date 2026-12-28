# 15. The journeys worker scales on due timers from the product chart

- Status: accepted
- Date: 2026-10-22

## Context

ADR 0009 left the journeys worker scaling on CPU and working hours only: the `resana-service`
library chart (3.0.0, vendored unchanged per ADR 0002) builds each component's KEDA ScaledObject
from a fixed set of triggers (Kafka lag, CPU, cron) and has no way to add another. KEDA allows one
ScaledObject per workload, so a second ScaledObject next to the library's is not an option either.

The obvious extra trigger, KEDA's `postgresql` scaler counting `journey_timers`, does not fit
Pazira as it is:

- `journey_timers` has `FORCE ROW LEVEL SECURITY`; a query outside a tenant sees no rows unless it
  sets `app.bypass_rls`, which a KEDA query cannot do in a reliable order, so it would need a
  `SECURITY DEFINER` function added by a migration;
- KEDA would need database credentials. The only ones the chart has are the owner's
  (`<release>-pg-owner`); a read-only monitoring role needs CloudNativePG managed roles, which live
  in the library's Cluster template.

The worker already counts what matters: `/metrics` exports `pazira_journey_timers_due`, computed at
every scrape with the same cross-tenant session that claims the timers.

## Decision

The product chart renders the journeys ScaledObject itself (`templates/scaledobject.yaml`) and
hands the library a copy of the values with journeys' KEDA switched off, so every other component
still gets the library's ScaledObject and journeys gets exactly one:

- the same CPU and working-hours cron triggers, read from `components.journeys.keda` as before;
- a `prometheus` trigger on `max(pazira_journey_timers_due{namespace, service})` (each replica
  reports the same total) with `threshold: perReplica` — one replica for every 100 due timers by
  default, between `minReplicas` and `maxReplicas`.

`components.journeys.keda.dueTimers` (`enabled`, `prometheus`, `perReplica`) is described in
`values.schema.json`; with `enabled: false` the chart renders the library's ScaledObject as before.

The cron windows also changed from `6-3` to `0-3,6` (Saturday to Wednesday): KEDA's cron parser
rejects a day range that wraps around the week.

## Consequences

- The worker grows with the backlog, not only with CPU: a morning of reminders and escalations is
  absorbed within about a minute (scrape and polling intervals of 30 seconds each).
- If Prometheus is unavailable, the CPU and cron triggers still apply and KEDA reports the failing
  trigger on the ScaledObject; the backlog alert of the runbook still fires.
- No database credentials or schema changes for scaling; KEDA only talks to Prometheus.
- When `resana-service` offers a Prometheus (or PostgreSQL) trigger, `templates/scaledobject.yaml`
  goes back to a single `include` and the values stay where they are.
