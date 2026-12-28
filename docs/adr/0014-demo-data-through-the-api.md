# 14. Demo data goes through the API

- Status: accepted
- Date: 2026-10-22, revised 2026-12-09 (ADR 0016: no in-process seed, no personas)

## Context

Screenshots, GIFs and e2e tests need a believable story: a contract waiting for a signature, one
waiting for the employer, an offer, a withdrawal, someone in her second month.

## Decision

`make seed-demo` (`scripts/seed_demo.py`) runs against the compose stack. It does what people do
there:

- the demo people sign up on Resana Core's pages and add their mobiles, with the codes Core sends
  them read from Mailpit;
- the owner creates the organisation with Pazira's console client, so Core installs Pazira;
- Resana operations move the organisation to a plan and, the first time, publish the demo's
  labour-law pack (fictional figures);
- HR, the manager, IT, the lawyer and the CEO use Pazira's API with their own tokens, and the new
  hires use the portal's.

The new hire in her second month is registered with a start date in the past, which Pazira
accepts with a warning. The journeys worker then fires her due timers, as it would for anyone. The
seed changes nothing when it runs a second time: people sign in instead of signing up, and an
organisation that already has new hires is left alone. `--env <person>` prints that person's
token and the organisation's id (`make token`).

## Consequences

The demo can never show a state the product cannot reach. The e2e job runs the seed before the
browser tests, so a change to an endpoint or to Core's flows breaks the seed there first.
