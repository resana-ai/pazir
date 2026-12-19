import "server-only";
import { headers } from "next/headers";
import { safeReturnTo } from "./oidc";

/** The proxy selects the local page when the session cookie is present but the API rejects it. */
export async function loginForRequest(locale?: string): Promise<string> {
  const path = (await headers()).get("x-pazira-portal-request-path");
  const returnTo = safeReturnTo(path ?? (locale === "en" ? "/en" : "/"));
  return "/api/auth/login?" + new URLSearchParams({ returnTo });
}
