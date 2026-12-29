# Runbook: PaziraApiAvailability

**Alert:** the API's 5xx ratio burns the 99.9% availability SLO (Sloth burn-rate alert).
**Severity:** `page` for fast burn, `ticket` for slow burn.

## 1. Look

- Grafana → _Pazira — service health_: error ratio per route, request rate, latency.
- Logs (Loki): `{service_name="pazira-api"} | json | level="error"`; every problem response carries a
  `trace_id` you can open in Tempo.
- `kubectl -n pazira get pods,rollouts,events --sort-by=.lastTimestamp`

## 2. Common causes

| Symptom                                           | Likely cause                        | Action                                                                                                         |
| ------------------------------------------------- | ----------------------------------- | -------------------------------------------------------------------------------------------------------------- |
| 5xx started with a release                        | regression                          | `kubectl argo rollouts abort pazira-api -n pazira` (canary), or promote the previous chart version in `gitops` |
| `ConnectionRefused` / pool timeouts to PostgreSQL | CNPG failover, PgBouncer saturation | `kubectl cnpg status pazira-pg -n pazira`; check `cnpg_backends_total`; scale the Pooler                       |
| 502/504 from Core calls                           | Core Platform API degraded          | check Core status; the API keeps answering reads from its authorisation cache for 60 s                         |
| `readyz` failing                                  | DB unreachable                      | check NetworkPolicy changes and the dependency's namespace                                                     |

## 3. Recover and follow up

1. Mitigate first (rollback, scale, fail over); confirm the error ratio is back under 0.1%.
2. Post in the incident channel with the `trace_id`s you used.
3. For every `page`, a blameless postmortem in `docs/postmortems/` within 5 working days.
