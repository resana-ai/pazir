import { readdirSync } from "node:fs";
import { NextRequest } from "next/server";
import { describe, expect, it } from "vitest";
import { SESSION_COOKIE } from "./lib/constants";
import proxy from "./proxy";

/** The panel's proxy with Next's own request and next-intl's middleware, as `next start` runs it. */
const visit = (path: string, session?: string) => {
  const request = new NextRequest(`http://localhost:3000${path}`);
  if (session) request.cookies.set(SESSION_COOKIE, session);
  return proxy(request);
};

describe("the panel's proxy", () => {
  it.each(["", "/en", "/fa"])("protects every panel section and keeps the link at %s", (prefix) => {
    const routes = readdirSync("src/app/[locale]/(app)", { withFileTypes: true })
      .filter((entry) => entry.isDirectory() && /^[a-z]/i.test(entry.name))
      .map((entry) => entry.name);
    expect(routes).toContain("calendar");
    for (const route of routes) {
      const target = `${prefix}/${route}?status=waiting&part=two`;
      const response = visit(target);
      expect(response.status, target).toBe(307);
      const login = new URL(response.headers.get("location") ?? "");
      expect(login.pathname).toBe("/api/auth/login");
      expect(login.searchParams.get("returnTo")).toBe(target);
    }
  });

  it("selects the actual request target if a present session expires after the proxy", () => {
    const target = "/en/calendar?date=2026-08-20&view=week";
    const request = new NextRequest(`http://localhost:3000${target}&_rsc=transient`);
    request.cookies.set(SESSION_COOKIE, "invalid");
    request.headers.set("x-pazira-request-path", "/settings");
    const response = proxy(request);
    expect(response.headers.get("x-middleware-request-x-pazira-request-path")).toBe(target);
  });

  it("sends a person who is not signed in to sign in, back to the page they asked for", () => {
    const response = visit("/en/new-hires?status=invited");
    expect(response.status).toBe(307);
    const login = new URL(response.headers.get("location") ?? "");
    expect(login.pathname).toBe("/api/auth/login");
    expect(login.searchParams.get("returnTo")).toBe("/en/new-hires?status=invited");
  });

  it("lets the landing page through, and a signed-in person anywhere", () => {
    expect(visit("/").headers.get("location")).toBeNull();
    expect(visit("/dashboard", "tok").headers.get("location")).toBeNull();
  });

  it("keeps next-intl's rewrite inside this server", () => {
    const rewrite = visit("/dashboard", "tok").headers.get("x-middleware-rewrite");
    expect(new URL(rewrite ?? "").origin).toBe("http://localhost:3000");
    expect(new URL(rewrite ?? "").pathname).toBe("/fa/dashboard");
  });
});
