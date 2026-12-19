import { type NextRequest, NextResponse } from "next/server";
import createMiddleware from "next-intl/middleware";
import { routing } from "./i18n/routing";
import { BASE_PATH, IDLE_SECONDS, SESSION_COOKIE } from "./lib/constants";

const intl = createMiddleware(routing);

/** Steps of the portal that need the new hire signed in (paths without /welcome and the locale). */
const STEPS =
  /^\/(ask|consent|offer|contract|profile|bank|documents|equipment|first-week|team|check-ins|letters|my-data)?(\/|$)/;

/**
 * Preserve the raw listening origin for same-site locale rewrites. The router compares with
 * request.url, while nextUrl aliases IPv4 and IPv6 loopback addresses to localhost.
 * Never build an origin from the incoming Host or X-Forwarded-Host header.
 */
function keepInternal(response: NextResponse, request: NextRequest): NextResponse {
  const target = response.headers.get("x-middleware-rewrite");
  if (target) {
    const original = new URL(request.url);
    const proxyOrigin = new URL(request.nextUrl.origin);
    const url = new URL(target, original);
    const numericLoopback = original.hostname === "[::1]" || /^127(?:\.\d{1,3}){3}$/.test(original.hostname);
    const aliased =
      numericLoopback &&
      proxyOrigin.hostname === "localhost" &&
      proxyOrigin.port === original.port &&
      proxyOrigin.protocol === original.protocol;
    if (url.origin === original.origin || (aliased && url.origin === proxyOrigin.origin)) {
      const destination = aliased ? original : proxyOrigin;
      destination.pathname = url.pathname;
      destination.search = url.search;
      response.headers.set("x-middleware-rewrite", destination.href);
    }
  }
  return response;
}

export default function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl;
  const localized = pathname.replace(/^\/welcome(?=\/|$)/, "") || "/";
  const bare = localized.replace(/^\/(fa|en)(?=\/|$)/, "") || "/";
  const signedIn = Boolean(request.cookies.get(SESSION_COOKIE)?.value);
  if (STEPS.test(bare)) {
    const destination = new URLSearchParams(search);
    let returnTo = localized + search;
    if (destination.has("_rsc")) {
      destination.delete("_rsc");
      returnTo = localized + (destination.size ? "?" + destination.toString() : "");
    }
    if (!signedIn) {
      const login = new URL(BASE_PATH + "/api/auth/login", request.url);
      login.searchParams.set("returnTo", returnTo);
      return NextResponse.redirect(login);
    }
    // The API may reject a stale cookie later. Only a known step can be restored.
    request.headers.set("x-pazira-portal-request-path", returnTo);
  } else {
    request.headers.delete("x-pazira-portal-request-path");
  }
  const response = keepInternal(intl(request), request);
  if (signedIn) {
    // a sliding 15-minute window: each request keeps the session, inactivity ends it
    response.cookies.set(SESSION_COOKIE, request.cookies.get(SESSION_COOKIE)?.value ?? "", {
      httpOnly: true,
      secure: request.nextUrl.protocol === "https:",
      sameSite: "lax",
      path: BASE_PATH,
      maxAge: IDLE_SECONDS,
    });
  }
  return response;
}

export const config = {
  matcher: ["/", "/((?!api|_next|_vercel|.*\\..*).*)"],
};
