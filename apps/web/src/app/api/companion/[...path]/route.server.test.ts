import { NextRequest } from "next/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

let token: string | undefined = "token-1";
vi.mock("next/headers", () => ({
  cookies: async () => ({
    get: (name: string) => (name === "pazira_session" && token ? { value: token } : undefined),
  }),
}));
vi.mock("@/lib/session", () => ({ getMe: async () => ({ org_id: "org_1" }) }));

import { DELETE, GET, POST } from "./route";

const SITE = "https://app.example.com";
const DEVICE = "cdv_06H2HS0F89R5D26E11HFHNMXGG";

function call(method: "GET" | "POST" | "DELETE", path: string, headers: Record<string, string> = {}) {
  const request = new NextRequest(`${SITE}/api/companion/${path}`, {
    method,
    headers: { host: "app.example.com", ...(method === "GET" ? {} : { origin: SITE }), ...headers },
  });
  const handler = method === "GET" ? GET : method === "POST" ? POST : DELETE;
  return handler(request, { params: Promise.resolve({ path: path.split("/") }) });
}

describe("/api/companion/*", () => {
  let fetcher: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    token = "token-1";
    vi.stubEnv("PAZIRA_LEGACY_CORE", "true");
    vi.stubEnv("RESANA_CORE_URL", "https://core.example.com");
    fetcher = vi.fn().mockResolvedValue(new Response(JSON.stringify({ code: "123-456-789" }), { status: 201 }));
    vi.stubGlobal("fetch", fetcher);
  });

  afterEach(() => {
    vi.unstubAllEnvs();
    vi.unstubAllGlobals();
  });

  it("starts a pairing on Core as the signed-in person, in their organisation", async () => {
    const response = await call("POST", "pairings");
    expect(response.status).toBe(201);
    const [url, init] = fetcher.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("https://core.example.com/platform/v1/companion/pairings");
    expect(init.headers).toMatchObject({ Authorization: "Bearer token-1", "X-Resana-Org": "org_1" });
  });

  it("is the previous Core's: on Core v2 nothing passes", async () => {
    vi.stubEnv("PAZIRA_LEGACY_CORE", "");
    expect((await call("POST", "pairings")).status).toBe(404);
    expect(fetcher).not.toHaveBeenCalled();
  });

  it("lists, reads and unpairs browsers, and reaches nothing else", async () => {
    fetcher.mockResolvedValueOnce(new Response("{}", { status: 200 }));
    fetcher.mockResolvedValueOnce(new Response("{}", { status: 200 }));
    fetcher.mockResolvedValueOnce(new Response(null, { status: 204 }));
    expect((await call("GET", "devices")).status).toBe(200);
    expect((await call("GET", "status")).status).toBe(200);
    expect((await call("DELETE", `devices/${DEVICE}`)).status).toBe(204);
    expect(fetcher.mock.calls.map(([url]) => url)).toEqual([
      "https://core.example.com/platform/v1/companion/devices",
      "https://core.example.com/platform/v1/companion/status",
      `https://core.example.com/platform/v1/companion/devices/${DEVICE}`,
    ]);
    fetcher.mockClear();
    for (const [method, path] of [
      ["GET", "work"],
      ["POST", "tasks"],
      ["POST", "call"],
      ["DELETE", "devices/../tasks"],
    ] as const) {
      expect((await call(method, path)).status).toBe(404);
    }
    expect(fetcher).not.toHaveBeenCalled();
  });

  it("refuses another site and a missing session", async () => {
    expect((await call("POST", "pairings", { origin: "https://evil.example.net" })).status).toBe(403);
    token = undefined;
    expect((await call("GET", "devices")).status).toBe(401);
    expect(fetcher).not.toHaveBeenCalled();
  });
});
