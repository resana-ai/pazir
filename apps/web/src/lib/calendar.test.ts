import { describe, expect, it } from "vitest";
import {
  addDays,
  byDay,
  CALENDAR_KINDS,
  type CalendarEvent,
  countOf,
  eventHref,
  isDayOff,
  milestoneDays,
  monthCounts,
  monthKey,
  monthView,
  parseKinds,
  parseMonth,
} from "./calendar";

describe("the calendar's month", () => {
  it("reads ?month= and falls back to the month of today", () => {
    expect(parseMonth("1405-08", "2026-11-12")).toEqual({ jy: 1405, jm: 8 });
    expect(parseMonth("1405-8", "2026-11-12")).toEqual({ jy: 1405, jm: 8 });
    expect(parseMonth(undefined, "2026-11-12")).toEqual({ jy: 1405, jm: 8 });
    expect(parseMonth("1405-13", "2026-03-21")).toEqual({ jy: 1405, jm: 1 });
    expect(parseMonth("2026-11", "2026-03-20")).toEqual({ jy: 1404, jm: 12 });
    expect(parseMonth("next", "2026-11-12")).toEqual({ jy: 1405, jm: 8 });
  });

  it("lays Aban 1405 out in whole weeks from Saturday to Friday", () => {
    const view = monthView({ jy: 1405, jm: 8 });
    expect(view.key).toBe("1405-08");
    expect([view.first, view.last]).toEqual(["2026-10-23", "2026-11-21"]);
    // 1 Aban 1405 is a Friday, so the grid opens on the Saturday before it
    expect(view.from).toBe("2026-10-17");
    expect(view.to).toBe("2026-11-27");
    expect(view.weeks).toHaveLength(6);
    expect(view.weeks.every((week) => week.length === 7)).toBe(true);
    expect(view.weeks[0]?.[6]).toBe(view.first);
    expect(view.weeks.flat()).toContain("2026-11-12");
    expect(new Date(`${view.from}T00:00:00Z`).getUTCDay()).toBe(6);
    expect([view.previous, view.next]).toEqual(["1405-07", "1405-09"]);
  });

  it("crosses the year in both directions and keeps the window inside the API's limit", () => {
    expect(monthView({ jy: 1405, jm: 1 }).previous).toBe("1404-12");
    expect(monthView({ jy: 1404, jm: 12 }).next).toBe("1405-01");
    expect(monthKey({ jy: 1405, jm: 3 })).toBe("1405-03");
    for (let jm = 1; jm <= 12; jm += 1) {
      const view = monthView({ jy: 1405, jm });
      const days = view.weeks.flat();
      expect(days.length).toBeLessThanOrEqual(42);
      expect(days[0]).toBe(view.from);
      expect(days.at(-1)).toBe(view.to);
    }
    expect(addDays("2026-12-31", 1)).toBe("2027-01-01");
    expect(addDays("2026-03-01", -1)).toBe("2026-02-28");
  });
});

describe("the calendar's events", () => {
  const events: CalendarEvent[] = [
    { kind: "start", day: "2026-11-14", new_hire_id: "nh_1", name_fa: "نیلوفر رضایی", ref_id: "nh_1" },
    { kind: "tasks_due", day: "2026-11-14", count: 3 },
    { kind: "tasks_due", day: "2026-11-15", count: 2, overdue: true },
    { kind: "probation_due", day: "2026-11-15", new_hire_id: "nh_1", ref_id: "prb_1" },
  ];

  it("reads the kinds of ?kinds= and treats nonsense as all of them", () => {
    expect(parseKinds("start,check_in")).toEqual(["start", "check_in"]);
    expect(parseKinds(["tasks_due", "start"])).toEqual(["start", "tasks_due"]);
    expect(parseKinds(" check_in , wages ")).toEqual(["check_in"]);
    expect(parseKinds("wages")).toEqual([...CALENDAR_KINDS]);
    expect(parseKinds(undefined)).toEqual([...CALENDAR_KINDS]);
  });

  it("groups by day in the order it was given and counts every task", () => {
    const days = byDay(events);
    expect([...days.keys()]).toEqual(["2026-11-14", "2026-11-15"]);
    expect(days.get("2026-11-14")?.map((event) => event.kind)).toEqual(["start", "tasks_due"]);
    expect(countOf(events, "tasks_due")).toBe(5);
    expect(countOf(events, "start")).toBe(1);
    expect(countOf(events, "check_in")).toBe(0);
    expect(milestoneDays("d30")).toBe(30);
    expect(milestoneDays(null)).toBe(0);
    expect(monthCounts(events, { first: "2026-11-15", last: "2026-11-21" })).toEqual({
      start: 0,
      signing_deadline: 0,
      check_in: 0,
      probation_due: 1,
      tasks_due: 2,
    });
  });

  it("knows the organisation's days off from the API's weekdays", () => {
    const none = new Set<string>();
    expect(isDayOff("2026-11-13", 6, [4], none)).toBe(true); // Friday
    expect(isDayOff("2026-11-12", 5, [4], none)).toBe(false); // Thursday
    expect(isDayOff("2026-11-12", 5, [3, 4], none)).toBe(true);
    expect(isDayOff("2026-11-14", 0, [4], new Set(["2026-11-14"]))).toBe(true);
    expect(isDayOff("2026-11-14", 0, [4], none)).toBe(false);
  });

  it("leads each event to the record behind it", () => {
    const hire = { day: "2026-11-14", new_hire_id: "nh_1", ref_id: "ref_1" };
    expect(eventHref({ kind: "start", ...hire })).toBe("/new-hires/nh_1");
    expect(eventHref({ kind: "signing_deadline", ...hire })).toBe("/new-hires/nh_1/contract");
    expect(eventHref({ kind: "check_in", ...hire })).toBe("/new-hires/nh_1/check-ins");
    expect(eventHref({ kind: "probation_due", ...hire })).toBe("/probation/ref_1");
    expect(eventHref({ kind: "tasks_due", day: "2026-11-14" })).toBe("/tasks");
  });
});
