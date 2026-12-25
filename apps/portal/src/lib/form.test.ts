import { describe, expect, it } from "vitest";
import { resultOf } from "./action-result";
import { emergencyContact, fieldErrors, idempotencyKey, text, uploadType } from "./form";

/** The portal's forms read as the API takes them; the actions that send them run in e2e/. */

const data = (fields: Record<string, string>) => {
  const form = new FormData();
  for (const [key, value] of Object.entries(fields)) form.set(key, value);
  return form;
};

describe("form fields", () => {
  it("reads text trimmed, and empty as not given", () => {
    const form = data({ national_id: " 0084575948 ", postal_code: " " });
    expect(text(form, "national_id")).toBe("0084575948");
    expect(text(form, "postal_code")).toBeNull();
    expect(text(form, "missing")).toBeNull();
  });

  it("sends an emergency contact only with both a name and a phone", () => {
    expect(emergencyContact(data({ emergency_name: "علی", emergency_phone: "09120000000" }))).toEqual({
      name: "علی",
      phone: "09120000000",
    });
    expect(emergencyContact(data({ emergency_name: "علی" }))).toBeNull();
  });

  it("keeps the form's idempotency key, so a retried submit is the same request", () => {
    expect(idempotencyKey(data({ idempotency_key: "key-1" }))).toEqual({ "Idempotency-Key": "key-1" });
    expect(idempotencyKey()["Idempotency-Key"]).toMatch(/^[0-9a-f-]{36}$/);
  });

  it("names an upload's type as the API takes it", () => {
    expect(uploadType("image/png")).toBe("image/png");
    expect(uploadType("image/heic")).toBe("application/pdf");
  });
});

describe("the API's answer", () => {
  it("passes on a success and turns a problem into a message and fields", () => {
    expect(resultOf({ data: { url: "https://files/c.pdf" }, response: new Response(null) })).toEqual({
      ok: true,
      data: { url: "https://files/c.pdf" },
    });
    const problem = {
      type: "x",
      title: "کد ملی نامعتبر است",
      status: 422,
      code: "invalid_identifier",
      field: "national_id",
    };
    expect(resultOf({ error: problem, response: new Response(null, { status: 422 }) })).toEqual({
      ok: false,
      message: "کد ملی نامعتبر است",
      code: "invalid_identifier",
      fields: { national_id: "کد ملی نامعتبر است" },
    });
    const invalid = { ...problem, field: undefined, errors: [{ loc: ["body", "sheba"], msg: "شبا نامعتبر" }] };
    expect(fieldErrors(invalid)).toEqual({ sheba: "شبا نامعتبر" });
  });

  it("reports a failure without a problem body", () => {
    const response = new Response("", { status: 503, statusText: "Unavailable" });
    expect(resultOf({ response })).toEqual({ ok: false, message: "Unavailable", code: "unexpected" });
  });
});
