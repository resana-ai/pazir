import { describe, expect, it } from "vitest";
import { pageData } from "./page-data";

describe("new hire page reads", () => {
  it("keeps a real empty inbox and an unsubmitted account distinct from an outage", () => {
    const response = new Response(null, { status: 200 });
    expect(pageData({ data: { items: [] }, response })).toEqual({ items: [] });
    expect(pageData({ data: { submitted: false }, response })).toEqual({ submitted: false });
    expect(pageData({ data: { id: "active" }, response }, "optional")).toEqual({ id: "active" });
  });

  it("only treats an optional resource's 404 as absent", () => {
    const missing = { response: new Response(null, { status: 404 }) };
    expect(pageData(missing, "optional")).toBeNull();
    expect(() => pageData(missing)).toThrow("Portal data unavailable");
  });

  it.each([200, 204, 401, 403, 429, 500, 503])("sends an empty %i response to the retry page", (status) => {
    const result = { response: new Response(null, { status }) };
    expect(() => pageData(result)).toThrow("Portal data unavailable");
    expect(() => pageData(result, "optional")).toThrow("Portal data unavailable");
  });

  it("does not pass the server error or stale data to the page", () => {
    const result = { data: { items: ["old"] }, response: new Response("Private correction", { status: 503 }) };
    expect(() => pageData(result)).toThrow(/^Portal data unavailable$/);
  });
});
