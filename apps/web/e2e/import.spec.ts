import { readFile } from "node:fs/promises";
import { expect, test } from "@playwright/test";
import { at, expectAccessible, langOf, onceOnly, signIn } from "./helpers";

/**
 * CSV import of new hires: a dry run checks every row and saves nothing, the rejected rows come
 * back as an error file, then the valid rows become drafts and the result page lists them.
 */
const T = {
  fa: {
    open: "وارد کردن از فایل",
    title: "وارد کردن نیروها از فایل CSV",
    file: "فایل CSV",
    check: "بررسی فایل",
    problems: /۱ ردیف مشکل دارد/,
    invalidMobile: "شماره‌ی موبایل درست نیست",
    errorFile: "دریافت فایل خطاها",
    importRows: /ثبت ۱ ردیف به‌صورت پیش‌نویس/,
    result: "نتیجه‌ی وارد کردن فایل",
    created: "۱ نیرو به‌صورت پیش‌نویس ثبت شد",
    inviteAll: "دعوت همه به پرتال",
    confirm: "تأیید",
    invited: "دعوت‌ها فرستاده شد",
  },
  en: {
    open: "Import CSV",
    title: "Import new hires from CSV",
    file: "CSV file",
    check: "Check the file",
    problems: /1 row has problems/,
    invalidMobile: "The mobile number is not valid",
    errorFile: "Download the error file",
    importRows: /Import 1 row as a draft/,
    result: "Import result",
    created: "1 new hire was created as a draft",
    inviteAll: "Invite everyone to the portal",
    confirm: "Confirm",
    invited: "Invitations sent",
  },
};

const PROJECT_DIGIT: Record<string, string> = { "desktop-fa": "1", "mobile-fa": "2", "desktop-en": "3" };

/** One valid row (a new mobile on every run) and one with a broken mobile number. */
function csv(project: string): { file: string; name: string } {
  const mobile = `0912${PROJECT_DIGIT[project] ?? "4"}${String(Date.now()).slice(-6)}`;
  const start = new Date(Date.now() + 30 * 24 * 3600 * 1000).toISOString().slice(0, 10);
  const name = `آرش نیک‌نام ${mobile.slice(-4)}`;
  const file = [
    "name,mobile,title,department,start_date,employment_kind",
    `${name},${mobile},کارشناس انبار,انبار,${start},temporary`,
    `رضا بی‌شماره,12345,راننده‌ی پخش,انبار,${start},temporary`,
  ].join("\n");
  return { file, name };
}

test("a CSV is checked row by row, then its valid rows become drafts", async ({ page }, info) => {
  const lang = langOf(info);
  const t = T[lang];
  await signIn(page, "sara", at(lang, "/new-hires"));
  await page.getByRole("link", { name: t.open }).click();
  await expect(page.getByRole("heading", { level: 1, name: t.title })).toBeVisible();
  await expectAccessible(page);

  const { file, name } = csv(info.project.name);
  await page.getByLabel(t.file).setInputFiles({
    name: "line-staff.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(file, "utf8"),
  });
  await page.getByRole("button", { name: t.check }).click();
  await expect(page.getByRole("heading", { name: t.problems })).toBeVisible();
  await expect(page.getByRole("cell", { name: t.invalidMobile })).toBeVisible();
  await expectAccessible(page);

  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: t.errorFile }).click(),
  ]);
  expect(download.suggestedFilename()).toMatch(/^import-errors-.+\.csv$/);
  const errors = await readFile(await download.path(), "utf8");
  expect(errors.startsWith("﻿")).toBe(true); // Excel opens it as UTF-8
  expect(errors).toContain(t.invalidMobile);

  await page.getByRole("button", { name: t.importRows }).click();
  await page.waitForURL(/\/new-hires\/import\/[\w-]+$/);
  await expect(page.getByRole("heading", { level: 1, name: t.result })).toBeVisible();
  await expect(page.getByRole("main").getByText(t.created)).toBeVisible();
  await expect(page.getByRole("link", { name })).toBeVisible();
  await expectAccessible(page);

  if (onceOnly(info)) {
    // the demo plan counts invitations per month, so only one project sends them
    await page.getByRole("button", { name: t.inviteAll }).click();
    await page.getByRole("alertdialog").getByRole("button", { name: t.confirm }).click();
    await expect(page.getByText(t.invited).first()).toBeVisible();
  }
});
