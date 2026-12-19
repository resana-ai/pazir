import { type BrandId, PRODUCTS } from "@resana/ui/brand";

/** httpOnly cookie with the new hire's access token; scoped to /welcome, apart from the HR panel. */
export const SESSION_COOKIE = "pazira_portal_session";
/** Short-lived state of an OIDC login in flight (state, PKCE verifier, return path), signed. */
export const OIDC_COOKIE = "pazira_portal_oidc";
/** The portal's base path; cookies and links stay under it. */
export const BASE_PATH = "/welcome";
/** Inactivity limit of a portal session (product doc §4: 15 minutes). */
export const IDLE_SECONDS = 15 * 60;

export const PRODUCT = "pazira" as const;
const KNOWN: readonly string[] = PRODUCTS.map((p) => p.id);
export const BRAND_ID = (KNOWN.includes(PRODUCT) ? PRODUCT : "resana") as BrandId;
