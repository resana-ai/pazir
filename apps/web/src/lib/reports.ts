/**
 * Reports (`GET /v1/reports/{name}`): each one its own page. Managers see four of them for their
 * own team; people operations see all seven. The API returns free-form JSON per report, so these
 * helpers narrow it before anything is drawn.
 */
export const REPORTS = [
  { name: "overview", managers: true },
  { name: "readiness", managers: true },
  { name: "tasks", managers: true },
  { name: "probation", managers: true },
  { name: "contracts", managers: false },
  { name: "documents", managers: false },
  { name: "check-ins", managers: false },
] as const;

export type ReportName = (typeof REPORTS)[number]["name"];

export function isReport(name: string): name is ReportName {
  return REPORTS.some((report) => report.name === name);
}

/** The reports one person may open: all for people operations, the team ones for managers. */
export function reportsFor(hr: boolean): ReportName[] {
  return REPORTS.filter((report) => hr || report.managers).map((report) => report.name);
}

export interface ReportFilters {
  from?: string;
  to?: string;
  department?: string;
  workplace_id?: string;
}

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

/** Filters from the page's query, keeping only well-formed values (the API rejects the rest). */
export function reportFilters(query: Record<string, string | string[] | undefined>): ReportFilters {
  const one = (key: string) => {
    const value = query[key];
    return (Array.isArray(value) ? value[0] : value)?.trim() || undefined;
  };
  const from = one("from");
  const to = one("to");
  const department = one("department")?.slice(0, 120);
  const workplace = one("workplace_id");
  return {
    ...(from && ISO_DATE.test(from) ? { from } : {}),
    ...(to && ISO_DATE.test(to) ? { to } : {}),
    ...(department ? { department } : {}),
    ...(workplace && /^[\w-]{1,40}$/.test(workplace) ? { workplace_id: workplace } : {}),
  };
}

export const num = (value: unknown): number | null =>
  typeof value === "number" && Number.isFinite(value) ? value : null;

export const record = (value: unknown): Record<string, unknown> =>
  value && typeof value === "object" && !Array.isArray(value) ? (value as Record<string, unknown>) : {};

export const rows = (value: unknown): Record<string, unknown>[] =>
  Array.isArray(value)
    ? value.filter((row): row is Record<string, unknown> => Boolean(row) && typeof row === "object")
    : [];

export const str = (value: unknown): string => (typeof value === "string" ? value : "");

/** `{ "sent": 3, "draft": 1 }` → entries with a numeric count, largest first. */
export function counts(value: unknown): [string, number][] {
  return Object.entries(record(value))
    .flatMap(([key, count]) => (num(count) === null ? [] : [[key, count as number] as [string, number]]))
    .sort((a, b) => b[1] - a[1]);
}

/** A report as a table for spreadsheets: its rows when it has them, else metric/value pairs. */
export function reportTable(report: Record<string, unknown>): unknown[][] {
  const list = rows(report.rows).length ? rows(report.rows) : rows(report.upcoming);
  if (list.length) {
    const headers = Object.keys(list[0] ?? {});
    return [
      headers,
      ...list.map((row) => headers.map((h) => (Array.isArray(row[h]) ? (row[h] as unknown[]).join(" ") : row[h]))),
    ];
  }
  const flat: unknown[][] = [["metric", "value"]];
  const walk = (prefix: string, value: unknown) => {
    if (value && typeof value === "object" && !Array.isArray(value)) {
      for (const [key, inner] of Object.entries(value)) walk(prefix ? `${prefix}.${key}` : key, inner);
    } else {
      flat.push([prefix, Array.isArray(value) ? value.join(" ") : value]);
    }
  };
  for (const [key, value] of Object.entries(report)) if (key !== "name" && key !== "filters") walk(key, value);
  return flat;
}
