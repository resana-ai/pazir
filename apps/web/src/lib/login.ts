import "server-only";
import { headers } from "next/headers";
import { safeReturnTo } from "./oidc";

/** The proxy selects the local page when the session cookie is present but the API rejects it. */
export async function loginForRequest(): Promise<string> {
  const path = (await headers()).get("x-pazira-request-path");
  const returnTo = safeReturnTo(path);
  return "/api/auth/login?" + new URLSearchParams({ returnTo });
}

/** Return a failed download to its panel. A referrer may identify the language, never a destination. */
export function loginForDownload(request: Request, panel: "/calendar" | `/new-hires/${string}`): Response {
  const login = new URL("/api/auth/login", request.url);
  const from = request.headers.get("referer");
  const page = from && URL.canParse(from) ? new URL(from) : null;
  const english =
    page?.origin === login.origin && (page.pathname === "/en" + panel || page.pathname.startsWith("/en" + panel + "/"));
  login.searchParams.set("returnTo", english ? "/en" + panel : panel);
  return Response.redirect(login, 303);
}
