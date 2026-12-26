import { beforeEach, describe, expect, it, vi } from "vitest";

const get = vi.fn();
vi.mock("@/lib/api/client", () => ({ api: async () => ({ GET: (...args: unknown[]) => get(...args) }) }));

const request = (query: string) =>
  [new Request(`http://panel.test/api/calendar?${query}`)] as unknown as Parameters<typeof import("./route").GET>;

describe("calendar download", () => {
  beforeEach(() => get.mockReset());

  it("streams the API's .ics for the window and the kinds asked for", async () => {
    const ics = new Response("BEGIN:VCALENDAR\r\nEND:VCALENDAR\r\n", {
      headers: { "content-disposition": 'attachment; filename="pazira-2026-10-23-2026-11-21.ics"' },
    });
    get.mockResolvedValue({ data: ics.body, response: ics });
    const { GET } = await import("./route");
    const response = await GET(...request("from=2026-10-23&to=2026-11-21&kinds=start,wages"));
    expect(get).toHaveBeenCalledWith("/v1/calendar.ics", {
      params: { query: { from: "2026-10-23", to: "2026-11-21", kinds: ["start"] } },
      parseAs: "stream",
    });
    expect(response.headers.get("content-type")).toBe("text/calendar; charset=utf-8");
    expect(response.headers.get("content-disposition")).toContain("pazira-2026-10-23-2026-11-21.ics");
    expect(response.headers.get("cache-control")).toBe("no-store");
    expect(await response.text()).toContain("BEGIN:VCALENDAR");

    const plain = new Response("BEGIN:VCALENDAR\r\n");
    get.mockResolvedValue({ data: plain.body, response: plain });
    const named = await GET(...request("from=2026-10-23&to=2026-11-21"));
    expect(get).toHaveBeenLastCalledWith("/v1/calendar.ics", {
      params: { query: { from: "2026-10-23", to: "2026-11-21", kinds: undefined } },
      parseAs: "stream",
    });
    expect(named.headers.get("content-disposition")).toBe('attachment; filename="pazira-2026-10-23-2026-11-21.ics"');
  });

  it.each([
    ["http://panel.test/en/calendar?month=1405-08", "/en/calendar"],
    ["https://other.test/en/calendar", "/calendar"],
    ["http://panel.test/en/calendar-plus", "/calendar"],
  ] as const)("recovers only the local panel language after expiry from %s", async (from, page) => {
    const { GET } = await import("./route");
    get.mockResolvedValueOnce({ response: new Response(null, { status: 401 }) });
    const args = request("from=2026-10-23&to=2026-11-21");
    args[0].headers.set("referer", from);
    const login = new URL((await GET(...args)).headers.get("location") ?? "");
    expect(login.pathname).toBe("/api/auth/login");
    expect(login.searchParams.get("returnTo")).toBe(page);
  });

  it("signs in again, passes problems on and refuses anything that is not two days", async () => {
    const { GET } = await import("./route");
    get.mockResolvedValueOnce({ response: new Response(null, { status: 401 }) });
    const login = await GET(...request("from=2026-10-23&to=2026-11-21"));
    expect(login.status).toBe(303);
    expect(login.headers.get("location")).toBe("http://panel.test/api/auth/login?returnTo=%2Fcalendar");
    get.mockResolvedValueOnce({
      error: { title: "اطلاعات واردشده معتبر نیست", status: 422 },
      response: new Response(null, { status: 422 }),
    });
    const invalid = await GET(...request("from=2026-11-21&to=2026-10-23"));
    expect(invalid.status).toBe(422);
    expect(await invalid.json()).toEqual({ title: "اطلاعات واردشده معتبر نیست", status: 422 });
    get.mockResolvedValueOnce({ response: new Response(null, { status: 502, statusText: "Bad Gateway" }) });
    expect(await (await GET(...request("from=2026-10-23&to=2026-11-21"))).json()).toEqual({
      title: "Bad Gateway",
      status: 502,
    });
    for (const odd of ["", "from=2026-10-23", "from=today&to=2026-11-21", "from=2026-10-23&to=../x"]) {
      expect((await GET(...request(odd))).status).toBe(404);
    }
    expect(get).toHaveBeenCalledTimes(3);
  });
});
