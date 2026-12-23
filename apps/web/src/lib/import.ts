import { isoToJalali } from "@resana/ui/jalali";
import { toCsv } from "./csv";

/**
 * The CSV import of new hires (`POST /v1/new-hires/import`): a dry run reports every row, then
 * the same file is sent again to create the valid rows as drafts. Nothing is sent to anyone.
 */
export interface ImportRow {
  row: number;
  ok: boolean;
  errors: string[];
  name?: string | null;
}

export interface ImportJob {
  id: string;
  filename: string;
  dry_run: boolean;
  rows_total: number;
  rows_ok: number;
  rows_failed: number;
  report: ImportRow[];
  created_new_hire_ids: string[];
}

/** The API's limit for one file (it reads at most 2 MB). */
export const IMPORT_MAX_BYTES = 2 * 1024 * 1024;
export const IMPORT_ACCEPT = ".csv,text/csv";

/** Row codes of the API's report (`domain/importing.py`); the panel words each one. */
export const IMPORT_ERRORS = [
  "name_required",
  "invalid_mobile",
  "duplicate_mobile_in_file",
  "invalid_start_date",
  "start_date_in_past",
  "invalid_employment_kind",
  "unknown_manager",
  "unknown_buddy",
  "unknown_workplace",
  "position_required",
  "too_many_rows",
  "empty_file",
  "duplicate_open_new_hire",
] as const;

/** Headers the API understands, in the reader's language (both are accepted). */
const HEADERS = {
  fa: ["نام", "موبایل", "ایمیل", "عنوان شغل", "واحد", "محل کار", "تاریخ شروع", "نوع همکاری", "مدیر", "همراه"],
  en: [
    "name",
    "mobile",
    "email",
    "title",
    "department",
    "workplace",
    "start_date",
    "employment_kind",
    "manager",
    "buddy",
  ],
} as const;

function plusDays(iso: string, days: number): string {
  const date = new Date(`${iso}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

/** A sample file with two fictional people starting three weeks after `today` (ISO, Tehran). */
export function sampleCsv(locale: "fa" | "en", today: string): string {
  const start = plusDays(today, 21);
  const { jy, jm, jd } = isoToJalali(start);
  const date = locale === "fa" ? `${jy}/${String(jm).padStart(2, "0")}/${String(jd).padStart(2, "0")}` : start;
  const rows =
    locale === "fa"
      ? [
          ["مهسا یزدانی", "09135550101", "", "کارشناس انبار", "انبار", "", date, "موقت", "", ""],
          ["کاوه رستمی", "09135550102", "kaveh@example.com", "راننده‌ی پخش", "انبار", "", date, "موقت", "", ""],
        ]
      : [
          ["Mahsa Yazdani", "09135550101", "", "Warehouse clerk", "Warehouse", "", date, "temporary", "", ""],
          [
            "Kaveh Rostami",
            "09135550102",
            "kaveh@example.com",
            "Delivery driver",
            "Warehouse",
            "",
            date,
            "temporary",
            "",
            "",
          ],
        ];
  return toCsv([HEADERS[locale], ...rows]);
}

/** The error file: one line per rejected row with every reason, worded by `describe`. */
export function errorCsv(
  job: Pick<ImportJob, "report">,
  labels: [string, string, string],
  describe: (code: string) => string,
) {
  const failed = job.report.filter((row) => !row.ok);
  return toCsv([labels, ...failed.map((row) => [row.row, row.name ?? "", row.errors.map(describe).join(" · ")])]);
}

/** New hires a real import created, with the name of their row (ids follow the valid rows). */
export function createdHires(job: Pick<ImportJob, "dry_run" | "report" | "created_new_hire_ids">) {
  if (job.dry_run) return [];
  const valid = job.report.filter((row) => row.ok);
  return job.created_new_hire_ids.map((id, index) => ({ id, name: valid[index]?.name ?? id }));
}
