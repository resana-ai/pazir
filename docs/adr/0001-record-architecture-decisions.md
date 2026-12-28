# 1. Record architecture decisions

- Status: accepted
- Date: 2026-10-22

## Context

Decisions that shape the code (stack, structure, contracts with Resana Core) need to stay visible to
everyone who joins later, together with the reason they were made.

## Decision

Every significant decision is an ADR in `docs/adr/NNNN-title.md` (Michael Nygard's format: context,
decision, consequences), reviewed in the same pull request as the change it describes. Superseded
ADRs stay in place with a link to their successor.

## Consequences

The "why" behind the structure is versioned with the code; reviewers can ask for an ADR when a pull
request changes architecture without one.
