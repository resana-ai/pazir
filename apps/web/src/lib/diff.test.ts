import { describe, expect, it } from "vitest";
import { changesOf, clausesOf, comparePair, countChanges, type VersionOption, wordCounts } from "./diff";

describe("template version diff", () => {
  it("narrows the API's clauses and diff entries", () => {
    expect(
      clausesOf([
        { id: "term", title: "مدت", body: "یک سال", locked: true },
        { title_fa: "قدیمی", body_fa: "متن" },
      ]),
    ).toEqual([
      { id: "term", title: "مدت", body: "یک سال", locked: true },
      { id: "2", title: "قدیمی", body: "متن", locked: false },
    ]);
    expect(
      changesOf([
        { clause_id: "term", status: "changed", title: "مدت", ops: [{ op: "equal", text: "مدت " }, { op: "bogus" }] },
        { clause_id: "new", status: "added" },
        { clause_id: "x", status: "renamed" },
        { status: "removed" },
      ]),
    ).toEqual([
      { id: "term", status: "changed", title: "مدت", ops: [{ op: "equal", text: "مدت " }] },
      { id: "new", status: "added", title: "", ops: [] },
    ]);
  });

  it("counts clauses by status and words by change", () => {
    const changes = changesOf([
      { clause_id: "a", status: "changed" },
      { clause_id: "b", status: "changed" },
      { clause_id: "c", status: "unchanged" },
      { clause_id: "d", status: "removed" },
    ]);
    expect(countChanges(changes)).toEqual({ added: 0, removed: 1, changed: 2, unchanged: 1 });
    expect(
      wordCounts([
        { op: "equal", text: "مدت این قرارداد " },
        { op: "delete", text: "یک سال" },
        { op: "insert", text: "دو سال تمام" },
        { op: "insert", text: " " },
      ]),
    ).toEqual({ inserted: 3, deleted: 2 });
  });

  it("compares the version with the one before it, or its base, unless told otherwise", () => {
    const options: VersionOption[] = [
      { id: "v3", number: 3, title: "سوم", status: "draft" },
      { id: "v2", number: 2, title: "دوم", status: "approved" },
      { id: "v1", number: 1, title: "اول", status: "retired" },
      { id: "b1", number: 1, title: "پایه", status: "approved", base: true },
    ];
    expect(comparePair(options, "v3", {})).toEqual({ from: "v2", to: "v3" });
    expect(comparePair(options, "v1", {})).toEqual({ from: "b1", to: "v1" });
    expect(comparePair(options, "v3", { from: "v1" })).toEqual({ from: "v1", to: "v3" });
    expect(comparePair(options, "v3", { from: "v2", to: "v1" })).toEqual({ from: "v2", to: "v1" });
    expect(comparePair(options, "v3", { from: "elsewhere", to: "nowhere" })).toEqual({ from: "v2", to: "v3" });
    expect(comparePair(options, "v2", { from: "v2" })).toEqual({ from: null, to: "v2" });
    expect(comparePair(options, "b1", {})).toEqual({ from: null, to: "b1" });
    expect(comparePair([{ id: "only", number: 1, title: "تنها", status: "approved" }], "only", {})).toEqual({
      from: null,
      to: "only",
    });
  });
});
