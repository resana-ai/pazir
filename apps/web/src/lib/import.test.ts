import { describe, expect, it } from "vitest";
import { createdHires, errorCsv, type ImportJob, sampleCsv } from "./import";

const job: ImportJob = {
  id: "imp_1",
  filename: "people.csv",
  dry_run: false,
  rows_total: 3,
  rows_ok: 2,
  rows_failed: 1,
  report: [
    { row: 2, ok: true, errors: [], name: "مهسا یزدانی" },
    { row: 3, ok: false, errors: ["invalid_mobile", "start_date_in_past"], name: "=bad" },
    { row: 4, ok: true, errors: [], name: "کاوه رستمی" },
  ],
  created_new_hire_ids: ["nh_1", "nh_2"],
};

describe("CSV import", () => {
  it("writes a sample in the reader's language, three weeks ahead", () => {
    const fa = sampleCsv("fa", "2026-10-22");
    expect(fa.startsWith("﻿نام,موبایل,ایمیل,عنوان شغل")).toBe(true);
    expect(fa).toContain("1405/08/21"); // 2026-11-12
    const en = sampleCsv("en", "2026-10-22");
    expect(en.split("\r\n")[0]).toBe(
      "﻿name,mobile,email,title,department,workplace,start_date,employment_kind,manager,buddy",
    );
    expect(en).toContain("2026-11-12");
    expect(en.trim().split("\r\n")).toHaveLength(3);
  });

  it("lists only the rejected rows in the error file, with every reason", () => {
    const text = errorCsv(job, ["ردیف", "نام", "مشکل‌ها"], (code) => code.toUpperCase());
    expect(text).toBe("﻿ردیف,نام,مشکل‌ها\r\n3,'=bad,INVALID_MOBILE · START_DATE_IN_PAST\r\n");
  });

  it("pairs the created new hires with the names of the valid rows", () => {
    expect(createdHires(job)).toEqual([
      { id: "nh_1", name: "مهسا یزدانی" },
      { id: "nh_2", name: "کاوه رستمی" },
    ]);
    expect(createdHires({ ...job, dry_run: true })).toEqual([]);
    expect(createdHires({ ...job, report: [] })).toEqual([
      { id: "nh_1", name: "nh_1" },
      { id: "nh_2", name: "nh_2" },
    ]);
  });
});
