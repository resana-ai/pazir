import { expect, it, vi } from "vitest";
import { everyPage } from "./pages";

const rows = Array.from({ length: 230 }, (_, n) => n);

it("collects what stands behind the first hundred", async () => {
  const load = vi.fn(async (cursor?: string) => {
    const at = Number(cursor ?? 0);
    return { items: rows.slice(at, at + 100), next_cursor: at + 100 < rows.length ? String(at + 100) : null };
  });
  expect(await everyPage(load)).toEqual(rows);
  expect(load).toHaveBeenCalledTimes(3);
});

it("ends when the same page is named again", async () => {
  const load = vi.fn(async () => ({ items: [1], next_cursor: "a" }));
  expect(await everyPage(load)).toEqual([1, 1]);
});
