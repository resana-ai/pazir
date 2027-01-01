import { beforeEach, expect, it, vi } from "vitest";
import { decideProbation } from "@/lib/actions";

const post = vi.fn();
vi.mock("@/lib/api/client", () => ({ api: async () => ({ POST: post }) }));
vi.mock("@/lib/session", () => ({ getMe: vi.fn(), roles: vi.fn() }));
vi.mock("next/cache", () => ({ revalidatePath: vi.fn() }));

beforeEach(() => {
  post.mockReset().mockResolvedValue({ data: { final: false }, response: { ok: true } });
});

it("includes the agreed term in the vote and omits it after changing the decision", async () => {
  await decideProbation("review", "extend", "One more sprint", "2027-02-05");
  await decideProbation("review", "confirm", "", "2027-02-05");
  expect(post.mock.calls.map(([, request]) => request.body)).toEqual([
    { decision: "extend", note: "One more sprint", extend_until: "2027-02-05" },
    { decision: "confirm", note: null, extend_until: null },
  ]);
});

it("refuses an incomplete extension or an unknown decision before submitting a vote", async () => {
  expect((await decideProbation("review", "extend")).ok).toBe(false);
  expect((await decideProbation("review", "")).ok).toBe(false);
  expect(post).not.toHaveBeenCalled();
});
