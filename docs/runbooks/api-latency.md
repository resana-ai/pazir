# Runbook: PaziraApiLatency

**Alert:** fewer than 99% of API requests finish within 500 ms (Sloth burn-rate alert).

## 1. Look

- Grafana → _Pazira — service health_: p95 by route; compare with request rate (is it load?).
- Tempo: open slow traces (`duration > 500ms`, `service.name = pazira-api`) and find the span that
  dominates — SQL, a Core call or the app itself.

## 2. Common causes

| Symptom                        | Likely cause         | Action                                                                                  |
| ------------------------------ | -------------------- | --------------------------------------------------------------------------------------- |
| One route slow, SQL spans long | missing index or N+1 | `EXPLAIN (ANALYZE, BUFFERS)` on staging data; ship an index in an expand-only migration |
| All routes slow, CPU at limit  | under-provisioned    | check HPA (`kubectl get hpa -n pazira`); raise `maxReplicas` in `gitops`                |
| Core spans slow                | Core degraded        | Core status page; authorisation results are cached for 60 s                             |
| Slow after deploy              | regression           | abort the canary: `kubectl argo rollouts abort pazira-api -n pazira`                    |

## 3. Follow up

Add a regression test or a k6 threshold for the route (`load/`), then close the alert.
