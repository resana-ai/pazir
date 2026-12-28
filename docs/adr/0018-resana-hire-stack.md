# 18. Pazira joins the Resana Hire Stack (Tier A, the previous Core)

- **Status:** superseded by [0016](0016-run-on-the-vendored-real-core.md), [0017](0017-drafts-from-core-hire-records.md) and [0019](0019-features-that-need-the-previous-core.md)
- **Date:** 2026-11-06

## Context

Six Resana hiring products were built to run alone, each with its own stand-in for Resana Core.
Their integration points (Kadr's hire event, Pazira's draft from a Kadr or Fori hire, Moaref's
referral status, Ahanroba's "send to Kadr", the product gateway) were written against the Platform
API contract but had never met each other, and several did not line up: the tenant travelled in
the CloudEvents `tenantid` extension while consumers read it from the payload, `source_ref` was an
object on one side and a string on the other, and the gateway existed on no Core.

## Decision

All six products keep their standalone mode unchanged and gain an ecosystem mode on one shared
platform, vendored identically into every repository as `ecosystem/`:

- **Identity:** Keycloak (realm `resana`, Organizations) is the identity provider; Resana Core
  (Kadr's `apps/platform`) brokers it and stays the OIDC issuer every Tier A product trusts, so
  product scopes, `resana_actor`, audiences and organizations keep their Core semantics.
- **Tier A** (Kadr, Pazira, Moaref, Fori) run on the shared Core: they register their manifest at
  startup, publish CloudEvents to the shared Redpanda and read each other only through Core's
  gateway with short-lived, audience- and scope-limited tokens.
- **Tier B** (Ahanroba, Niroo) keep their own Core edition and sign-in; they use the stack's
  LiteLLM, and cross-product calls use a shared-Core client whose scopes come from an allow-list.
- **AI** goes through Core's AI module and LiteLLM aliases; **semantic search** through Core's
  vector API on Qdrant (PostgreSQL and a hashing embedder as fallbacks).

Pazira is a Tier A product: it registers its scopes, plans, MCP tool authority classes and copilot prompts with the shared Core at startup (`PAZIRA_CORE_REGISTER`), turns `kadr.candidate.hired` and `fori.candidate.hired` into onboarding drafts by reading the hand-over package through Core's gateway, and runs **Ask Pazira**: new hires ask in Persian or English and get answers grounded in the company handbook (Core's vector search on Qdrant + Core AI through LiteLLM), plus AI welcome kits for HR.

## Consequences

- One sign-in, one AI gateway with budgets and PII masking, one event backbone and one vector
  store for every product; a model or provider change is one line of LiteLLM configuration.
- The bundle is copied, not referenced: `ecosystem/scripts/vendor.sh` keeps the six copies equal,
  and `ecosystem/VERSION` says which one a repository carries.
- `ecosystem/tests/e2e/journey.py` is the contract test of the whole: it walks one hire from SSO
  through a partner transfer, the hire event, the gateway hand-over and the AI copilot.
- Tier B products do not share Core's sign-in yet; federating their Core editions with Keycloak is
  the next step.

## What became of it

This record was written when Pazira ran on the previous Core (`kadr_platform`) with Keycloak, a
registration `PUT` at start-up, the product gateway and a Qdrant vector store. The company moved all
of that to Resana Core v2 ([0016](0016-run-on-the-vendored-real-core.md)), and this decision no
longer describes anything that runs:

- identity is Core's own issuer, not Keycloak; products load their manifest
  (`deploy/resana/product.yaml`), they do not register with a `PUT` at start-up;
- hires reach Pazira as `core.hire.recorded` ([0017](0017-drafts-from-core-hire-records.md)), not
  through the gateway;
- Ask Pazira ranks the handbook with Core's `/ai/rerank`, there is no vector store;
- the `ecosystem/` bundle (0.5.0: the Keycloak realm, the previous Core's compose and Helm files,
  the end-to-end journey) described that stack, so Pazira no longer carries it; it stays in the
  history of the branch.

What lives on: the copilot (Ask Pazira, welcome kits, the 28 MCP tools), the team calendar and the
other product features, now on Core v2's mechanics; and the features that need the previous Core,
off unless a deployment asks for them ([0019](0019-features-that-need-the-previous-core.md)).
