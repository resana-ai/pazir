import { NextRequest } from "next/server";
import { expect, it, vi } from "vitest";

const get = vi.fn();
vi.mock("@/lib/api/client", () => ({ api: async () => ({ GET: get }) }));

it.each([
  ["http://panel.test/en/new-hires/nh_1/documents", "/en/new-hires/nh_1"],
  ["http://panel.test/en/new-hires/nh_10", "/new-hires/nh_1"],
  ["http://other.test/en/new-hires/nh_1", "/new-hires/nh_1"],
  ["invalid", "/new-hires/nh_1"],
] as const)("returns to the same hire panel without replaying an export from %s", async (from, page) => {
  const { GET } = await import("./route");
  get.mockReset().mockResolvedValueOnce({ response: new Response(null, { status: 401 }) });
  const request = new NextRequest("http://panel.test/api/new-hires/nh_1/export", { headers: { referer: from } });
  const response = await GET(request, { params: Promise.resolve({ id: "nh_1" }) });
  const login = new URL(response.headers.get("location") ?? "");
  expect(response.status).toBe(303);
  expect(login.pathname).toBe("/api/auth/login");
  expect(login.searchParams.get("returnTo")).toBe(page);
  expect(get).toHaveBeenCalledOnce();
});
