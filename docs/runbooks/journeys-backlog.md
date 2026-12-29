# Runbook: PaziraJourneysBacklog

**Alert:** `pazira_journey_timers_due` stays above 500 for 15 minutes, or
`pazira_journey_loop_failures_total` grows, or timers reach `failed`.
**Severity:** `ticket` (reminders and check-ins arrive late); `page` if `first_day` timers fail on a
working day.

## 1. Look

- Grafana → _Pazira — journeys_: due timers, fired per minute, loop failures per loop
  (`timers`, `housekeeping`, `relay`, `consumer`).
- `kubectl -n pazira get pods -l app.kubernetes.io/component=journeys`; `kubectl logs` with
  `| json | event="timer_failed"` shows the kind, the key and the exception.
- Failed timers of one new hire (metadata only, with a ticket):
  `GET /api/v1/ops/journeys/{new_hire_id}` with `X-Ops-Ticket`.

## 2. Common causes

| Symptom                                   | Likely cause                             | Action                                                                                       |
| ----------------------------------------- | ---------------------------------------- | -------------------------------------------------------------------------------------------- |
| due count grows, no failures              | worker not running or scaled to zero     | check the ScaledObject and the Deployment; `kubectl scale` to 2 while you investigate        |
| due count grows, replicas stay at the min | KEDA cannot read the due-timer metric    | `kubectl -n pazira describe scaledobject pazira-journeys`; can KEDA reach Prometheus?        |
| one kind fails with `HTTPStatusError 5xx` | Core notifications or documents degraded | nothing to do: the timer retries with back-off (2–16 min) and fires when Core is back        |
| one hire's timers fail after 5 attempts   | data that the step cannot handle         | fix the data, then `POST /api/v1/ops/journeys/{id}/repair` to replan from the current state  |
| `relay` failures                          | Kafka unreachable                        | outbox rows stay pending and are published when Kafka is back; check NetworkPolicy and Kafka |
| `housekeeping` failures on renders        | Core's render service refuses the HTML   | look at `pdf_status` of the contract; the queue retries; a bad template version needs a fix  |

## 3. Recover and follow up

1. Confirm `pazira_journey_timers_due` drains and `failed` timers are repaired.
2. Late reminders are fine; a missed `first_day` or `probation_due` escalation is not: tell the
   organisation's HR through support.

## Set aside

An event, answer or audit entry that the receiver refuses for good (Core answers 403, 404 or 422, or it is too large for Kafka) is set aside so that the others go on. It keeps its content and a mark in the column `refused` of `outbox`. While Core or Kafka is away nothing is set aside: the rows wait and are sent in order when it is back.

| Mark       | What it is                                      | State                                                                                                    | Alert                          |
| ---------- | ----------------------------------------------- | -------------------------------------------------------------------------------------------------------- | ------------------------------ |
| `entry`    | anything else                                   | closed until you send it again                                                                           | `PaziraOutboxRefused` (ticket) |
| `deletion` | about the deletion or export of a person's data | a request, or our answer to it, stays open and is tried again every minute; an audit entry waits for you | `PaziraDeletionOpen` (page)    |

`PaziraOutboxWaiting` (page) rings when a row without a mark waits too long, `PaziraOutboxMeasureMissing` (ticket) when nobody measures. The API reads the numbers from the database (`pazira_outbox_refused`, `pazira_outbox_oldest_waiting_seconds`), so they survive a restart.

Find the rows:

```sql
SELECT id, topic, key, refused, created_at, published_at IS NULL AS open
FROM outbox WHERE refused IS NOT NULL ORDER BY created_at;
```

The reason is in the log of the time, under the id of the row. Remove the cause first (the company removed the product, a scope is missing, a fault in our code). Then send the row again:

```sql
UPDATE outbox SET refused = NULL, published_at = NULL WHERE id = '...';
```

If it is refused again, the mark comes back. Never delete a row with the mark `deletion`: the person's request is not finished. If the company no longer exists in Core, write that down with the ticket and clear the mark.

The topic `incoming` holds events of the bus that could not be handled five times. They are handled again here and never go on the bus.

Before you go back to the version without the mark, finish the open rows: the step back closes the rows only this version can work on, and keeps them.
