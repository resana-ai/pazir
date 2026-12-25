import { expect, it, vi } from "vitest";
import { portalState } from "./session";

const read = vi.hoisted(() => vi.fn());
vi.mock("next/headers", () => ({ cookies: async () => ({ has: () => true }) }));
vi.mock("./api/client", () => ({ api: async () => ({ GET: read }) }));

it.each([
  [401, "signed-out"],
  [404, "no-invitation"],
] as const)("handles HTTP %i as %s", async (status, kind) => {
  read.mockResolvedValueOnce({ response: { status } });
  await expect(portalState()).resolves.toEqual({ kind });
});

it.each([403, 429, 503])("does not tell the hire they have no invitation on HTTP %i", async (status) => {
  read.mockResolvedValueOnce({ response: { status } });
  await expect(portalState()).rejects.toThrow("Could not load onboarding");
});
