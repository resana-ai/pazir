import { isoToJalali, jalaliMonthLength, jalaliToIso, jalaliWeekday } from "@resana/ui/jalali";

/** The kinds of things the team calendar shows, in the order a day lists them. */
export const CALENDAR_KINDS = ["start", "signing_deadline", "check_in", "probation_due", "tasks_due"] as const;
export type CalendarKind = (typeof CALENDAR_KINDS)[number];

export interface CalendarEvent {
  kind: CalendarKind;
  day: string;
  new_hire_id?: string | null;
  name_fa?: string | null;
  position_title?: string | null;
  status?: string | null;
  readiness?: "ready" | "at_risk" | "blocked" | null;
  ref_id?: string | null;
  milestone?: string | null;
  count?: number | null;
  overdue?: boolean;
}

export interface Month {
  jy: number;
  jm: number;
}

export interface MonthView extends Month {
  /** `1405-08`: the value of `?month=`. */
  key: string;
  /** First and last day of the Jalali month, ISO. */
  first: string;
  last: string;
  /** The whole weeks around it (Saturday to Friday), which is what the grid shows and the API is asked for. */
  from: string;
  to: string;
  weeks: string[][];
  previous: string;
  next: string;
}

const pad = (value: number) => String(value).padStart(2, "0");

export function monthKey({ jy, jm }: Month): string {
  return `${jy}-${pad(jm)}`;
}

export function addDays(iso: string, days: number): string {
  const date = new Date(`${iso}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

function shift({ jy, jm }: Month, delta: number): Month {
  const index = jy * 12 + (jm - 1) + delta;
  return { jy: Math.floor(index / 12), jm: (index % 12) + 1 };
}

/** `?month=1405-08`, or the month of today when it is missing or not a month. */
export function parseMonth(value: string | undefined, today: string): Month {
  const match = /^(\d{4})-(\d{1,2})$/.exec(value ?? "");
  if (match) {
    const jy = Number(match[1]);
    const jm = Number(match[2]);
    if (jy >= 1300 && jy <= 1500 && jm >= 1 && jm <= 12) return { jy, jm };
  }
  const { jy, jm } = isoToJalali(today);
  return { jy, jm };
}

export function monthView(month: Month): MonthView {
  const { jy, jm } = month;
  const length = jalaliMonthLength(jy, jm);
  const first = jalaliToIso(jy, jm, 1);
  const last = jalaliToIso(jy, jm, length);
  const from = addDays(first, -jalaliWeekday(jy, jm, 1));
  const to = addDays(last, 6 - jalaliWeekday(jy, jm, length));
  const weeks: string[][] = [];
  for (let day = from; day <= to; day = addDays(day, 7)) {
    weeks.push(Array.from({ length: 7 }, (_, index) => addDays(day, index)));
  }
  return {
    jy,
    jm,
    key: monthKey(month),
    first,
    last,
    from,
    to,
    weeks,
    previous: monthKey(shift(month, -1)),
    next: monthKey(shift(month, 1)),
  };
}

/** `?kinds=start,check_in` → the kinds it names; nothing or nonsense means all of them. */
export function parseKinds(value: string | string[] | undefined): CalendarKind[] {
  const asked = (Array.isArray(value) ? value : (value ?? "").split(",")).map((item) => item.trim());
  const kinds = CALENDAR_KINDS.filter((kind) => asked.includes(kind));
  return kinds.length > 0 ? kinds : [...CALENDAR_KINDS];
}

export function byDay<E extends { day: string }>(events: readonly E[]): Map<string, E[]> {
  const days = new Map<string, E[]>();
  for (const event of events) {
    const list = days.get(event.day);
    if (list) list.push(event);
    else days.set(event.day, [event]);
  }
  return days;
}

/**
 * Whether a day is off: the organisation's weekend (the API's weekdays, Monday = 0) or a holiday.
 * `column` is the day's place in the Saturday-first week.
 */
export function isDayOff(iso: string, column: number, weekend: readonly number[], holidays: ReadonlySet<string>) {
  return weekend.includes((column + 5) % 7) || holidays.has(iso);
}

/** Where an event leads: the record behind it. */
export function eventHref(event: CalendarEvent): string {
  switch (event.kind) {
    case "start":
      return `/new-hires/${event.new_hire_id}`;
    case "signing_deadline":
      return `/new-hires/${event.new_hire_id}/contract`;
    case "check_in":
      return `/new-hires/${event.new_hire_id}/check-ins`;
    case "probation_due":
      return `/probation/${event.ref_id}`;
    case "tasks_due":
      return "/tasks";
  }
}

/** The days of a check-in milestone: `d30` → 30. */
export function milestoneDays(milestone: string | null | undefined): number {
  return Number((milestone ?? "").replace(/^d/, "")) || 0;
}

/** How many things a set of events stands for: every task of a "tasks due" row counts. */
export function countOf(events: readonly CalendarEvent[], kind: CalendarKind): number {
  return events
    .filter((event) => event.kind === kind)
    .reduce((sum, event) => sum + (kind === "tasks_due" ? (event.count ?? 0) : 1), 0);
}

/** What a month holds of each kind, counting only the days of the month itself. */
export function monthCounts(
  events: readonly CalendarEvent[],
  view: Pick<MonthView, "first" | "last">,
): Record<CalendarKind, number> {
  const inMonth = events.filter((event) => event.day >= view.first && event.day <= view.last);
  return Object.fromEntries(CALENDAR_KINDS.map((kind) => [kind, countOf(inMonth, kind)])) as Record<
    CalendarKind,
    number
  >;
}
