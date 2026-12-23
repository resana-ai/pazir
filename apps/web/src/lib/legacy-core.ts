/**
 * Whether this deployment runs on the previous Resana Core (`kadr_platform`) and may use what only
 * it offers: the company's brand colors (`/platform/v1/public/orgs/{id}/appearance`) and the
 * browser companion (`/platform/v1/companion/*`). Resana Core v2 has neither route, so both are
 * off unless `PAZIRA_LEGACY_CORE` is `true` (docs/adr/0019-features-that-need-the-previous-core.md).
 * Read at request time, never baked into the build.
 */
export function legacyCore(): boolean {
  return process.env.PAZIRA_LEGACY_CORE === "true";
}
