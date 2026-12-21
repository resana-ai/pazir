import { validPagePath } from "./lib/route-segments";
// Next.js 16 renamed middleware.ts to proxy.ts: locale routing (next-intl) + a session gate.
import { type NextRequest, NextResponse } from "next/server";
import createMiddleware from "next-intl/middleware";
import { SESSION_COOKIE } from "./lib/constants";
import { routing } from "./i18n/routing";

const intl = createMiddleware(routing);

/** Pages that need "Sign in with Resana" (paths without the locale prefix). */
const PROTECTED = [
  /^\/(dashboard|calendar|new-hires|drafts|tasks|signatures|probation|templates|letters|bulk|onboarding-templates|reports|settings)(\/|$)/,
];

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
  if (!validPagePath(pathname)) return new NextResponse(null, { status: 404 });
  const bare = pathname.replace(/^\/(fa|en)(?=\/|$)/, "") || "/";
  const signedArea = PROTECTED.some((pattern) => pattern.test(bare));
  if (signedArea) {
    const params = new URLSearchParams(search);
    let returnTo = pathname + search;
    if (params.has("_rsc")) {
      params.delete("_rsc");
      returnTo = pathname + (params.size ? "?" + params.toString() : "");
    }
    if (!request.cookies.get(SESSION_COOKIE)?.value) {
      const login = new URL("/api/auth/login", request.url);
      login.searchParams.set("returnTo", returnTo);
      return NextResponse.redirect(login);
    }
    // If the API rejects a present cookie after routing, preserve this server-selected path.
    request.headers.set("x-pazira-request-path", returnTo);
  } else {
    request.headers.delete("x-pazira-request-path");
  }
  return keepInternal(intl(request), request);
}

export const config = {
  matcher: ["/", "/((?!api|_next|_vercel|.*\\..*).*)"],
};
