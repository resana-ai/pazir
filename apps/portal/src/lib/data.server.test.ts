import { isRedirectError } from "next/dist/client/components/redirect-error";
import { describe, expect, it, vi } from "vitest";
import { ApiError, load, loadIfAllowed } from "./data";

vi.mock("next/headers", () => ({
  headers: async () => new Headers({ "x-pazira-portal-request-path": "/en/documents?tab=review" }),
}));

const response = (status: number) => new Response(null, { status, statusText: `S${status}` });

/** What a page loader threw: Next's own redirect and not-found signals, or another error. */
async function thrown(run: Promise<unknown>): Promise<unknown> {
  try {
    await run;
  } catch (error) {
    return error;
  }
  throw new Error("nothing was thrown");
}

describe("page loaders", () => {
  it("returns data, signs in again on 401 and shows not-found on 404", async () => {
    expect(await load(Promise.resolve({ data: { id: 1 }, response: response(200) }))).toEqual({ id: 1 });
    const again = await thrown(load(Promise.resolve({ response: response(401) })));
    expect(isRedirectError(again)).toBe(true);
    expect(String((again as { digest: string }).digest)).toContain(
      ";/api/auth/login?returnTo=%2Fen%2Fdocuments%3Ftab%3Dreview;",
    );
    const missing = await thrown(load(Promise.resolve({ response: response(404) })));
    expect((missing as { digest: string }).digest).toBe("NEXT_HTTP_ERROR_FALLBACK;404");
  });

  it("throws an ApiError with the problem otherwise", async () => {
    const problem = { type: "x", title: "خطا", status: 500, code: "internal", trace_id: "abc" };
    const failure = await thrown(load(Promise.resolve({ error: problem, response: response(500) })));
    expect(failure).toBeInstanceOf(ApiError);
    expect((failure as ApiError).problem.trace_id).toBe("abc");
    await expect(load(Promise.resolve({ error: "boom", response: response(503) }))).rejects.toThrow("503 unexpected");
  });

  it("hides sections a role may not see", async () => {
    expect(await loadIfAllowed(Promise.resolve({ response: response(403) }))).toBeNull();
    expect(await loadIfAllowed(Promise.resolve({ data: [1], response: response(200) }))).toEqual([1]);
  });
});
