import { describe, expect, it } from "vitest";
import { isProblem } from "./problem";

// The client itself (the session token, organisation and language on every call) runs against the
// API in the end-to-end tests.
describe("API problems", () => {
  it("recognises RFC 9457 problems", () => {
    expect(isProblem({ type: "https://x/problems/not-found", status: 404, title: "x", code: "not_found" })).toBe(true);
    expect(isProblem({ ok: true })).toBe(false);
    expect(isProblem(null)).toBe(false);
  });
});
