import { beforeEach, expect, it, vi } from "vitest";
import { queueCounts } from "./queues";

const get = vi.hoisted(() => vi.fn());
vi.mock("./api/client", () => ({ api: async () => ({ GET: get }) }));

beforeEach(() => {
  get.mockReset();
});

it("counts every visible task and review while requesting only one entry", async () => {
  get.mockImplementation((path: string) => {
    return { data: { items: [{}], total: path === "/v1/tasks" ? 129 : 236 } };
  });
  expect(await queueCounts(false)).toMatchObject({ tasks: 129, probation: 236 });
  expect(get.mock.calls.map(([path]) => path)).not.toContain("/v1/drafts");
  expect(get.mock.calls.map(([path]) => path)).not.toContain("/v1/signatures/pending");
  expect(get).toHaveBeenCalledWith("/v1/tasks", {
    params: { query: { mine: true, status: ["pending"], include_total: true, limit: 1 } },
  });
  expect(get).toHaveBeenCalledWith("/v1/probation-reviews", {
    params: { query: { status: ["open", "awaiting_decision"], offset: 0, limit: 1 } },
  });
});

it("loads personal signatures independently of HR access", async () => {
  get.mockImplementation(() => ({ data: { items: [{}], count: 233 } }));
  const hr = await queueCounts(true, false);
  expect(hr.signatures).toBeUndefined();
  expect(hr.drafts).toBe(233);
  expect(get).toHaveBeenCalledWith("/v1/drafts", { params: { query: { limit: 1 } } });
  expect(get.mock.calls.map(([path]) => path)).not.toContain("/v1/signatures/pending");
  expect((await queueCounts(false, true)).signatures).toBe(233);
  expect(get).toHaveBeenCalledWith("/v1/signatures/pending", { params: { query: { limit: 1 } } });
});

it("does not present a partial page as a total while the API is being upgraded", async () => {
  get.mockImplementation(() => ({ data: { items: [{}], next_cursor: "next" } }));
  const counts = await queueCounts(false, true);
  expect(counts.signatures).toBeUndefined();
  expect(counts.tasks).toBeUndefined();
  expect(counts.probation).toBeUndefined();
});
