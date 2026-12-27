import { describe, expect, it } from "vitest";
import { bodyParts, type LetterTemplate, lettersOfKind } from "./letters";

const letter = (over: Partial<LetterTemplate>): LetterTemplate => ({
  id: "ltp",
  kind: "welcome",
  number: 1,
  title: "نامه",
  body: "متن",
  status: "approved",
  base: false,
  version: 1,
  ...over,
});

describe("letter templates", () => {
  it("uses the organisation's approved letter, else Resana's base", () => {
    const base = letter({ id: "base", base: true });
    const all = [
      base,
      letter({ id: "v1", number: 1, status: "approved" }),
      letter({ id: "v2", number: 2, status: "in_review" }),
      letter({ id: "other", kind: "probation_confirmed", number: 3, status: "draft" }),
    ];
    const welcome = lettersOfKind(all, "welcome");
    expect(welcome.own.map((l) => l.id)).toEqual(["v2", "v1"]);
    expect(welcome.base?.id).toBe("base");
    expect(welcome.inUse?.id).toBe("v1");
    expect(welcome.open?.id).toBe("v2");
    const confirmed = lettersOfKind(all, "probation_confirmed");
    expect(confirmed.inUse).toBeNull();
    expect(confirmed.open?.id).toBe("other");
    expect(lettersOfKind([base], "welcome")).toMatchObject({ inUse: base, open: null, own: [] });
  });

  it("splits a body into text and placeholders", () => {
    expect(bodyParts("{{employee_name}} عزیز، روز اول {{ start_date }} است.")).toEqual([
      { text: "{{employee_name}}", placeholder: true },
      { text: " عزیز، روز اول ", placeholder: false },
      { text: "{{ start_date }}", placeholder: true },
      { text: " است.", placeholder: false },
    ]);
  });
});
