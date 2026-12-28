# 7. Persian first: no Accept-Language redirect

- Status: accepted
- Date: 2026-10-22

## Context

Routing uses `fa` (default, unprefixed) and `en` (`/en/…`). Many people in Iran use an
English-language operating system or browser, so next-intl's default locale detection sent them to
the English site.

## Decision

`localeDetection: false`: the unprefixed URL is always Persian; English is chosen explicitly with
the locale switcher and kept in the URL.

## Consequences

Links are stable and shareable regardless of the reader's browser language.
