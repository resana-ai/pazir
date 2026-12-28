# Threat model (STRIDE)

Scope: the Pazira HR panel, the new-hire portal, the API, the MCP server, the journeys worker and
their data. Baseline: OWASP ASVS
level 2. Update this document with every high-risk feature (personal data, money, AI actions,
public endpoints).

## Assets

| Asset                                 | Where                                                                  | Sensitivity |
| ------------------------------------- | ---------------------------------------------------------------------- | ----------- |
| Access tokens ("Sign in with Resana") | `httpOnly` cookie on the web origin; `Authorization` header to the API | high        |
| Tenant data                           | PostgreSQL, isolated per organisation with Row-Level Security          | high        |
| Personal data (names, phones, emails) | PostgreSQL; contact keys are HMACs; sensitive fields AES-GCM encrypted | high        |
| Secrets (DB, OIDC client, keys)       | Vault → External Secrets → Kubernetes Secret                           | critical    |
| Audit trail                           | Core's tamper-evident audit log (`core.audit.ingest`)                  | high        |
| Identity documents and Sheba numbers  | S3 (AES-GCM per organisation, object lock for signed contracts)        | critical    |
| Signatures and signed contracts       | `signature_records` hash chain + WORM copy in S3                       | critical    |
| Free-text check-in answers            | PostgreSQL, encrypted; shared with the manager only by choice          | high        |

## Trust boundaries

Browser ↔ web (BFF) · phone ↔ portal (BFF, `/welcome`) · web/portal ↔ API · agents ↔ MCP (through
Core's gateway) · API/journeys ↔ Core Platform API · API/journeys ↔ Kafka, PostgreSQL and S3.

## Threats and mitigations

| STRIDE                 | Threat                                            | Mitigation                                                                                           | Test                                           |
| ---------------------- | ------------------------------------------------- | ---------------------------------------------------------------------------------------------------- | ---------------------------------------------- |
| Spoofing               | Forged or replayed token                          | JWT verified against Core's JWKS: signature, `iss`, `aud`, `exp`; PKCE + `state` on login            | `test_security.py`                             |
| Spoofing               | An agent acting as a person on human-only actions | tokens with an `act` claim are agents; `require(..., human_only=True)` answers 403                   | `test_security.py`                             |
| Tampering              | Cross-tenant writes through a bug                 | RLS `FORCE` on every tenant table with `app.tenant_id`; the app role is not a superuser              | `test_row_level_security_isolates_tenants`     |
| Tampering              | Lost updates                                      | `ETag`/`If-Match` with row locks (412 stale, 428 missing)                                            | contract tests                                 |
| Repudiation            | "I never did that"                                | every effectful action writes an audit event (actor, agent, action, target)                          | outbox tests                                   |
| Information disclosure | Personal data in logs or events                   | structlog redaction processor; events carry ids only; audit `details` hold no personal data          | `test_text_and_phone.py`, outbox tests         |
| Information disclosure | Open redirect after login                         | `safeReturnTo` only accepts same-origin relative paths                                               | `oidc.test.ts`                                 |
| Denial of service      | Bursts on public endpoints                        | gateway rate limits; cursor pagination capped at 100; request timeouts                               | k6 smoke (`load/`)                             |
| Elevation of privilege | Missing scope or relation checks                  | `require(scope, *relations)` on every route; MCP tools call the same checks                          | `test_mcp_tools_authenticate_like_rest`        |
| Elevation of privilege | Agent performs an outward or critical action      | MCP authority classes: `outward` → `pending_approval` per Core policy, `critical` → `requires_human` | `test_mcp_gate_follows_the_authority_contract` |
| Spoofing               | Someone else signs with a forwarded invitation    | the portal session must belong to the mobile HR registered; the signing code goes to that mobile     | `test_contracts.py`                            |
| Tampering              | Signing a different text than the one shown       | the challenge and the signature name the PDF's SHA-256; a changed hash is refused                    | `test_contracts.py`                            |
| Repudiation            | "I never signed this"                             | hash-chained signature records (IP, user agent, time, method) and a certificate PDF; WORM copy       | `test_contracts.py`                            |
| Information disclosure | HR or the owner reading identity documents        | named sensitive readers only; masked values for HR; 60-second watermarked links; views audited       | `test_documents.py`                            |
| Information disclosure | Portal data left on a shared phone                | 15-minute idle limit, cookie scoped to `/welcome`, `no-store`, `Clear-Site-Data` on sign-out         | `auth.test.ts` (portal)                        |
| Tampering              | Malicious uploads                                 | size and type limits, malware scan before storing, files never served inline from the API origin     | `test_journey.py`                              |
| Denial of service      | Guessing OTP codes                                | 5 attempts per challenge, 3 codes per 15 minutes, 10 per day, counted in their own transaction       | `test_contracts.py`                            |
| Elevation of privilege | An agent ends a probation or signs                | `complete_probation_review` is `critical` and signing is `human_only`: `requires_human`              | `test_checkins_probation.py`                   |
| Elevation of privilege | One person deciding a probation alone             | two matching decisions from the configured roles; never automatic                                    | `test_checkins_probation.py`                   |

## Privacy

- `core.dsr.requested` is handled with export and erasure, then reported back to Core; covered by an
  integration test.
- Retention follows the product doc's "data retention" table; each row is a CronJob with a test.
- Free-text check-in answers stay with HR unless the new hire shares them with the manager;
  reports hide groups smaller than five people.
- Erasure keeps what labour and tax law require (signed contracts, insurance records) and says so
  in the DSR report; legal hold stops every deletion.
