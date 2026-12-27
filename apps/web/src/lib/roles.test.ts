import { describe, expect, it } from "vitest";
import { rolesOf } from "./roles";

describe("what the panel shows", () => {
  it("lets owners and admins run the organisation, as the API does", () => {
    for (const relation of ["owner", "admin"]) {
      expect(rolesOf([relation])).toMatchObject({ admin: true, hr: true, reader: false });
    }
  });

  it("gives people operations everything but administration, and others their own roles", () => {
    expect(rolesOf(["employee", "pazira_people_ops", "pazira_sensitive_reader"])).toEqual({
      hr: true,
      admin: false,
      signatory: false,
      legal: false,
      reader: true,
    });
    expect(rolesOf(["employee", "pazira_legal_reviewer"])).toMatchObject({ hr: false, legal: true });
    expect(rolesOf(["employee", "pazira_signatory"])).toMatchObject({ hr: false, signatory: true });
    expect(rolesOf([])).toEqual({ hr: false, admin: false, signatory: false, legal: false, reader: false });
  });
});
