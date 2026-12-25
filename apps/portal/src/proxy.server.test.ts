import { readdirSync } from "node:fs";
import { join } from "node:path";
import { NextRequest } from "next/server";
import { describe, expect, it } from "vitest";
import { IDLE_SECONDS, SESSION_COOKIE } from "./lib/constants";
import proxy from "./proxy";

/** The portal's proxy with Next's own request and next-intl's middleware, as `next start` runs it. */
const visit = (path: string, session?: string) => {
  const request = new NextRequest(`http://localhost:3002${path}`, { nextConfig: { basePath: "/welcome" } });
  if (session) request.cookies.set(SESSION_COOKIE, session);
  return proxy(request);
};

describe("the portal's proxy", () => {
  const steps = readdirSync(join(import.meta.dirname, "app", "[locale]", "(portal)"), { withFileTypes: true })
    .filter((entry) => entry.isDirectory())
    .map((entry) => entry.name);

  it.each(steps)("preserves the %s step on first sign-in and on session expiry", (step) => {
    for (const language of ["", "/en"]) {
      const target = `${language}/${step}?from=portal`;
      const url = `/welcome${target}&_rsc=prefetch`;
      const first = visit(url);
      expect(first.status).toBe(307);
      const login = new URL(first.headers.get("location") ?? "");
      expect(login.pathname).toBe("/welcome/api/auth/login");
      expect(login.searchParams.get("returnTo")).toBe(target);
      const resumed = visit(url, "stale");
      expect(resumed.headers.get("x-middleware-request-x-pazira-portal-request-path")).toBe(target);
    }
  });

  it("sends a new hire who is not signed in to sign in, back to the step they asked for", () => {
    for (const [path, back] of [
      ["/welcome/documents?from=sms", "/documents?from=sms"],
      ["/welcome/en/contract", "/en/contract"],
      ["/welcome/en/documents?from=mail&_rsc=transport", "/en/documents?from=mail"],
      ["/welcome/en", "/en"],
      ["/welcome", "/"],
    ] as const) {
      const response = visit(path);
      expect(response.status).toBe(307);
      const login = new URL(response.headers.get("location") ?? "");
      expect(login.pathname).toBe("/welcome/api/auth/login");
      expect(login.searchParams.get("returnTo")).toBe(back);
    }
  });

  it.each([
    ["/welcome/en/documents?q=abc&_rsc=transport", "/en/documents?q=abc"],
    ["/welcome/en/ask", "/en/ask"],
    ["/welcome/letters?sort=recent", "/letters?sort=recent"],
    ["/welcome/en/check-ins/first?from=team", "/en/check-ins/first?from=team"],
    ["/welcome/en/AB12CD34", null],
  ] as const)("uses only a server-selected step on a stale session at %s", (path, expected) => {
    const request = new NextRequest("http://localhost:3002" + path, { nextConfig: { basePath: "/welcome" } });
    request.cookies.set(SESSION_COOKIE, "expired");
    request.headers.set("x-pazira-portal-request-path", "/team");
    const response = proxy(request);
    expect(response.headers.get("x-middleware-request-x-pazira-portal-request-path")).toBe(expected);
  });

  it("lets the signed-out page and an invitation link through", () => {
    expect(visit("/welcome/signed-out").headers.get("location")).toBeNull();
    expect(visit("/welcome/AB12CD34").headers.get("location")).toBeNull();
  });

  it("keeps a signed-in new hire's session for another fifteen idle minutes", () => {
    const response = visit("/welcome/documents", "tok");
    expect(response.headers.get("location")).toBeNull();
    const cookie = response.cookies.get(SESSION_COOKIE);
    expect(cookie?.value).toBe("tok");
    expect(cookie?.maxAge).toBe(IDLE_SECONDS);
    expect(cookie?.path).toBe("/welcome");
    expect(cookie?.httpOnly).toBe(true);
  });

  it("keeps next-intl's rewrite inside this server", () => {
    const rewrite = visit("/welcome/documents", "tok").headers.get("x-middleware-rewrite");
    expect(rewrite).not.toBeNull();
    expect(new URL(rewrite ?? "").origin).toBe("http://localhost:3002");
    expect(new URL(rewrite ?? "").pathname).toMatch(/\/fa\/documents$/);
  });
});
