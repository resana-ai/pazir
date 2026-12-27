import { describe, expect, it } from "vitest";
import { counts, isReport, num, record, reportFilters, reportTable, reportsFor, rows, str } from "./reports";

describe("reports", () => {
  it("knows its reports and who may open them", () => {
    expect(isReport("check-ins")).toBe(true);
    expect(isReport("salaries")).toBe(false);
    expect(reportsFor(true)).toHaveLength(7);
    expect(reportsFor(false)).toEqual(["overview", "readiness", "tasks", "probation"]);
  });

  it("keeps only well-formed filters from the query", () => {
    expect(
      reportFilters({ from: "2026-10-01", to: "1405/08/01", department: "  مالی ", workplace_id: ["wpl_hq", "x"] }),
    ).toEqual({ from: "2026-10-01", department: "مالی", workplace_id: "wpl_hq" });
    expect(reportFilters({ workplace_id: "../etc", department: "" })).toEqual({});
  });

  it("narrows free-form JSON", () => {
    expect([num(3), num("3"), num(Number.NaN), num(null)]).toEqual([3, null, null, null]);
    expect(record([1])).toEqual({});
    expect(record({ a: 1 })).toEqual({ a: 1 });
    expect(rows([{ a: 1 }, null, 3])).toEqual([{ a: 1 }]);
    expect(rows("x")).toEqual([]);
    expect([str("a"), str(1)]).toEqual(["a", ""]);
    expect(counts({ sent: 1, completed: 4, odd: "x" })).toEqual([
      ["completed", 4],
      ["sent", 1],
    ]);
  });

  it("turns a report into a table for spreadsheets", () => {
    expect(
      reportTable({
        name: "readiness",
        filters: {},
        rows: [{ name_fa: "نیلوفر", readiness: "at_risk", gaps: ["contract_not_signed", "tasks_overdue"] }],
      }),
    ).toEqual([
      ["name_fa", "readiness", "gaps"],
      ["نیلوفر", "at_risk", "contract_not_signed tasks_overdue"],
    ]);
    expect(reportTable({ name: "probation", filters: {}, upcoming: [{ due_date: "2026-12-01" }] })).toEqual([
      ["due_date"],
      ["2026-12-01"],
    ]);
    expect(
      reportTable({
        name: "contracts",
        filters: {},
        by_status: { sent: 2 },
        median_hours_to_sign: null,
        tags: ["a", "b"],
      }),
    ).toEqual([
      ["metric", "value"],
      ["by_status.sent", 2],
      ["median_hours_to_sign", null],
      ["tags", "a b"],
    ]);
  });
});
