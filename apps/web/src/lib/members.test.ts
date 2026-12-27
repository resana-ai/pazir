import { describe, expect, it } from "vitest";
import { type Member, memberName, memberOptions } from "./members";

const MEMBERS: Member[] = [
  { user_id: "usr_1", name: "Bahram Karimi", role: "member", title: "Finance lead", department: "Finance" },
  { user_id: "usr_2", name: "Sara Mohammadi", role: "admin", department: "People" },
  { user_id: "usr_3", name: "Javad Rahimi", role: "member" },
];

describe("members", () => {
  it("shows the name behind an id, and the id when the person has left", () => {
    expect(memberName(MEMBERS, "usr_2")).toBe("Sara Mohammadi");
    expect(memberName(MEMBERS, "usr_gone")).toBe("usr_gone");
    expect(memberName(MEMBERS, null)).toBeNull();
    expect(memberName(MEMBERS, "")).toBeNull();
  });

  it("labels an option with the title, else the department, else the name alone", () => {
    expect(memberOptions(MEMBERS)).toEqual([
      { value: "usr_1", label: "Bahram Karimi · Finance lead" },
      { value: "usr_2", label: "Sara Mohammadi · People" },
      { value: "usr_3", label: "Javad Rahimi" },
    ]);
  });
});
