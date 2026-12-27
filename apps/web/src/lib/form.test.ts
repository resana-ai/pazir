import { describe, expect, it } from "vitest";
import { resultOf } from "./action-result";
import {
  articleSlug,
  channels,
  fieldErrors,
  idempotencyKey,
  list,
  oneOf,
  optional,
  positive,
  rials,
  text,
  workplaces,
} from "./form";

/** The panel's forms read as the API takes them; the actions that send them run in e2e/. */

const data = (fields: Record<string, string | string[]>) => {
  const form = new FormData();
  for (const [key, value] of Object.entries(fields)) for (const v of [value].flat()) form.append(key, v);
  return form;
};

const problem = (body: Record<string, unknown>, status = 422) => ({
  error: { type: "https://pazira.resana.ai/problems/x", status, ...body },
  response: new Response(null, { status }),
});

describe("form fields", () => {
  it("reads text trimmed, empty as not given, and closed lists with their fallback", () => {
    const form = data({ name: " نیلوفر رضایی ", empty: "  ", kind: "bogus", lang: "en" });
    expect(text(form, "name")).toBe("نیلوفر رضایی");
    expect(text(form, "missing")).toBe("");
    expect(optional(form, "empty")).toBeNull();
    expect(optional(form, "name")).toBe("نیلوفر رضایی");
    expect(oneOf(text(form, "kind"), ["temporary", "permanent"] as const, "temporary")).toBe("temporary");
    expect(oneOf(text(form, "lang"), ["fa", "en"] as const, "fa")).toBe("en");
    expect(list(data({ ids: ["ct_1", "", "ct_2"] }), "ids")).toEqual(["ct_1", "ct_2"]);
  });

  it("reads a wage typed in Tomans, in Persian or Latin digits, as Rials", () => {
    expect(rials(data({ wage: "18,000,000" }), "wage")).toBe(180_000_000);
    expect(rials(data({ wage: "۱۸٬۰۰۰٬۰۰۰" }), "wage")).toBe(180_000_000);
    expect(rials(data({ wage: "١٢٠٠٠" }), "wage")).toBe(120_000);
    expect(rials(data({}), "wage")).toBe(0);
    expect(positive(data({ day: "۱۵" }), "day")).toBe(15);
    expect(positive(data({ day: "0" }), "day")).toBeNull();
    expect(positive(data({ day: "" }), "day")).toBeNull();
    expect(positive(data({ day: "2.5" }), "day")).toBeNull();
  });

  it("keeps the form's idempotency key, so a retried submit is the same request", () => {
    expect(idempotencyKey(data({ idempotency_key: "key-1" }))).toEqual({ "Idempotency-Key": "key-1" });
    const fresh = idempotencyKey()["Idempotency-Key"];
    expect(fresh).toMatch(/^[0-9a-f-]{36}$/);
    expect(idempotencyKey(data({ idempotency_key: "" }))["Idempotency-Key"]).not.toBe(fresh);
  });

  it("sends a bulk send by SMS and e-mail unless the form narrowed it", () => {
    expect(channels(data({}))).toEqual(["sms", "email"]);
    expect(channels(data({ channels: ["sms", "fax"] }))).toEqual(["sms"]);
  });

  it("sends the workplaces back with the employer details, so saving never deletes them", () => {
    const sent = [
      { id: "wpl_hq", name: "دفتر مرکزی", address: "تهران" },
      { id: "wpl_wh", name: "انبار" },
      { name: "بی‌شناسه" },
    ];
    expect(workplaces(data({ workplaces: JSON.stringify(sent) }))).toEqual([
      { id: "wpl_hq", name: "دفتر مرکزی", address: "تهران" },
      { id: "wpl_wh", name: "انبار", address: null },
    ]);
    expect(workplaces(data({ workplaces: "{not json" }))).toEqual([]);
    expect(workplaces(data({ workplaces: '{"id":"x"}' }))).toEqual([]);
    expect(workplaces(data({}))).toEqual([]);
  });
});

describe("handbook articles", () => {
  it("get an id from a Latin title, and a fresh one from any other", () => {
    expect(articleSlug("  Parking & the Shuttle Bus! ")).toBe("parking-the-shuttle-bus");
    expect(articleSlug("A".repeat(80))).toBe("a".repeat(50));
    expect(articleSlug("پارکینگ و رفت‌وآمد", 1_000_000)).toBe(`article-${(1_000_000).toString(36)}`);
    expect(articleSlug("---")).toMatch(/^article-/);
  });
});

describe("the API's answer", () => {
  it("passes on the small values of a success", () => {
    expect(resultOf({ data: { id: "nh_1" }, response: new Response(null, { status: 201 }) })).toEqual({
      ok: true,
      data: { id: "nh_1" },
    });
    expect(resultOf({ response: new Response(null, { status: 204 }) })).toEqual({ ok: true, data: undefined });
  });

  it("turns a problem into a message, a code and field errors", () => {
    const answer = problem({
      title: "ورودی نامعتبر",
      code: "validation_error",
      errors: [{ loc: ["body", "mobile"], msg: "شماره‌ی موبایل نامعتبر است", type: "value_error" }],
      field: "start_date",
    });
    expect(resultOf(answer)).toEqual({
      ok: false,
      message: "ورودی نامعتبر",
      code: "validation_error",
      fields: { mobile: "شماره‌ی موبایل نامعتبر است", start_date: "ورودی نامعتبر" },
    });
    const notFound = {
      type: "https://pazira.resana.ai/problems/not-found",
      status: 404,
      title: "پیدا نشد",
      code: "not_found",
    };
    expect(fieldErrors(notFound)).toBeUndefined();
  });

  it("reports a failure without a problem body", () => {
    const response = new Response("", { status: 502, statusText: "Bad Gateway" });
    expect(resultOf({ response })).toEqual({ ok: false, message: "Bad Gateway", code: "unexpected" });
    expect(resultOf({ response: new Response("", { status: 500 }) })).toMatchObject({ message: "500" });
  });
});
