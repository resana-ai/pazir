import { NextRequest } from "next/server";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

const DISCOVERY = {
  issuer: "http://core.test",
  authorization_endpoint: "http://core.test/oauth/authorize",
  token_endpoint: "http://core.test/oauth/token",
};
const LOGIN = "http://localhost:3002/welcome/api/auth/login";

beforeEach(() => {
  vi.resetModules();
  vi.stubEnv("APP_URL", "http://localhost:3002/welcome");
  vi.stubEnv("OIDC_ISSUER", "http://core.test");
  vi.stubEnv("SESSION_SECRET", "test-session-secret-test-session-secret");
});
afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
});

const go = (response: Response) => response.headers.get("location");

it("lands on a readable page while Core is down, and asks Core again for the next person", async () => {
  const core = vi.fn(async (): Promise<Response> => Promise.reject(new TypeError("fetch failed")));
  vi.stubGlobal("fetch", core);
  const { GET: login } = await import("@/app/api/auth/login/route");
  expect(go(await login(new NextRequest(LOGIN)))).toBe("http://localhost:3002/welcome/signed-out?auth=failed");
  expect(go(await login(new NextRequest(`${LOGIN}?returnTo=/en/x`)))).toBe(
    "http://localhost:3002/welcome/en/signed-out?auth=failed",
  );
  core.mockResolvedValue(Response.json(DISCOVERY));
  expect(go(await login(new NextRequest(LOGIN)))).toMatch(/^http:\/\/core\.test\/oauth\/authorize\?/);
});

it("says so when the code cannot be exchanged", async () => {
  const { seal } = await import("./oidc");
  const cookie = `pazira_portal_oidc=${await seal({ state: "s", verifier: "v", returnTo: "/x" })}`;
  const { GET: callback } = await import("@/app/api/auth/callback/route");
  const back = () =>
    callback(
      new NextRequest("http://localhost:3002/welcome/api/auth/callback?code=c&state=s", { headers: { cookie } }),
    );
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) =>
      String(url).includes("well-known") ? Response.json(DISCOVERY) : Promise.reject(new TypeError("fetch failed")),
    ),
  );
  expect(go(await back())).toBe("http://localhost:3002/welcome/signed-out?auth=failed");
});

it("does not run in production with the development secret", async () => {
  const { checkProduction } = await import("./production");
  const live = { NODE_ENV: "production", APP_URL: "https://product.example" };
  expect(() => checkProduction(live)).toThrow("SESSION_SECRET");
  expect(() => checkProduction({ ...live, SESSION_SECRET: "dev-only-session-secret-change-me-000000" })).toThrow(
    "SESSION_SECRET",
  );
  expect(() => checkProduction({ ...live, SESSION_SECRET: "k9".repeat(20) })).not.toThrow();
  expect(() => checkProduction({ NODE_ENV: "production", APP_URL: "http://localhost:3000" })).not.toThrow();
});

it.each([
  ["/en/AB12CD34", "en"],
  ["/en?step=documents", "en"],
  ["/documents?tab=review", "fa"],
  ["/enter123", "fa"],
] as const)("keeps %s local and requests the %s UI at Core", async (returnTo, locale) => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) =>
      String(url).includes("well-known") ? Response.json(DISCOVERY) : Response.json({ access_token: "fixture" }),
    ),
  );
  const { GET: login } = await import("@/app/api/auth/login/route");
  const { GET: callback } = await import("@/app/api/auth/callback/route");
  const { OIDC_COOKIE } = await import("./constants");
  const page = await login(new NextRequest(LOGIN + "?" + new URLSearchParams({ returnTo })));
  const authorize = new URL(go(page) ?? "");
  const callbackUrl = LOGIN.replace("/login", "/callback");
  expect(authorize.searchParams.get("ui_locales")).toBe(locale);
  expect(authorize.searchParams.get("redirect_uri")).toBe(callbackUrl);
  expect(authorize.searchParams.has("lang")).toBe(false);
  expect(authorize.searchParams.has("returnTo")).toBe(false);
  expect(authorize.searchParams.get("prompt")).toBe("login");
  expect(authorize.href).not.toContain("AB12CD34");
  expect(page.headers.get("Referrer-Policy")).toBe("no-referrer");

  const state = authorize.searchParams.get("state") ?? "";
  const back = new NextRequest(callbackUrl + "?" + new URLSearchParams({ code: "ok", state }));
  back.cookies.set(OIDC_COOKIE, page.cookies.get(OIDC_COOKIE)?.value ?? "");
  expect(go(await callback(back))).toBe(LOGIN.replace("/api/auth/login", "") + returnTo);
});
