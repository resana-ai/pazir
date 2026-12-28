# 17. Drafts start from the hires other products record in Core

- Status: accepted
- Date: 2026-12-09

## Context

The product spec (§9) has Pazira consume each hiring product's own event: `kadr.candidate.hired`,
`niroo.candidate.status_changed` (`to = hired`) and `fori.candidate.hired`. Each one has its own
payload and its own way of saying where the hire is. Pazira would have to follow three contracts it
does not own, and a fourth hiring product would mean a fourth handler.

Resana Core now keeps the hire itself. A hiring product records it with `PUT /hires/{ref_id}`
(sealed, kept `CORE_HIRE_RECORD_DAYS`), and Core announces it as `core.hire.recorded`
`{org_id, product, ref_id, user_id}`. An onboarding product reads it with
`GET /products/{product}/hires/{ref_id}` only under a live grant for the reader; without one Core
answers 403 `consent_required`.

## Decision

`core.hire.recorded` is Pazira's only onboarding trigger. Pazira builds on no hiring product's
own events.

- The consumer subscribes to `core.hire` and drops `kadr.candidate`, `niroo.candidate` and
  `fori.candidate`. The manifest consumes `core.*` and Vaght's booking changes only.
- For each record Pazira reads the hire at Core under the person's grant (Fori's purpose is
  `pazira.onboarding`). It takes the name, mobile, e-mail, title, start date and department, and
  the employment type when it is one of Pazira's kinds. It makes a draft that needs HR's
  confirmation, with `source` = the recording product and `source_ref` = `{product, ref_id}`.
- An unknown or expired record, no grant, or an organisation that does not use Pazira (any
  more) means nothing to start from. Pazira logs it and moves on, so one record never blocks the
  consumer.
- The draft is keyed on `{product, ref_id}`. Recording the same hire again, or a redelivered
  event, returns the same draft.
- A hire from a hiring product had its offer accepted there, so Pazira starts from the contract
  (`409` on a new offer). Before this decision the rule was Kadr's alone.

## Consequences

- A new hiring product needs nothing in Pazira. It records hires in Core and asks the person for
  a grant to Pazira.
- What Pazira knows of a hire is what Core's record holds. A product that wants more onboarding
  data puts it in the record, not in its own event.
- `pazira.onboarding.completed` and `pazira.probation.ended` carry `source_ref`, so the hiring
  product finds its own hire.
- The spec's §9 rows for `kadr.*`, `niroo.*` and `fori.*` are superseded here. `docs/product.md`
  stays verbatim.
