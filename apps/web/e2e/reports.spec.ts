import { readFile } from "node:fs/promises";
import { expect, test } from "@playwright/test";
import { at, expectAccessible, langOf, onceOnly, signIn } from "./helpers";

/** Each report has its own page with filters and a CSV; managers see their team's four. */
const T = {
  fa: {
    title: "گزارش‌ها",
    all: "همه‌ی گزارش‌ها",
    names: [
      "مرور کلی",
      "آمادگی روز اول",
      "تسک‌های به‌موقع",
      "ارزیابی‌های دوره‌ی آزمایشی",
      "قراردادها",
      "مدارک",
      "چک‌این‌ها",
    ],
    department: "واحد",
    apply: "اعمال",
    csv: "دریافت CSV",
  },
  en: {
    title: "Reports",
    all: "All reports",
    names: [
      "Overview",
      "Day-one readiness",
      "Tasks on time",
      "Probation reviews",
      "Contracts",
      "Documents",
      "Check-ins",
    ],
    department: "Department",
    apply: "Apply",
    csv: "Download CSV",
  },
};

test("every report opens on its own page", async ({ page }, info) => {
  const lang = langOf(info);
  const t = T[lang];
  await signIn(page, "sara", at(lang, "/reports"));
  await expect(page.getByRole("heading", { level: 1, name: t.title })).toBeVisible();
  const index = page.getByRole("navigation", { name: t.all });
  await expect(index.getByRole("link")).toHaveCount(t.names.length);
  await expectAccessible(page);
  for (const name of t.names) {
    await page.goto(at(lang, "/reports"));
    await index.getByRole("link", { name, exact: true }).click();
    await expect(page.getByRole("heading", { level: 1, name, exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: t.csv })).toBeVisible();
    await expectAccessible(page);
  }
});

test("a report is filtered and downloaded as a CSV", async ({ page }, info) => {
  test.skip(!onceOnly(info), "one project is enough for the download");
  const t = T.fa;
  await signIn(page, "sara", "/reports/readiness");
  await page.getByLabel(t.department).fill("انبار");
  await page.getByRole("button", { name: t.apply }).click();
  await page.waitForURL(/department=/);
  await expect(page.getByRole("heading", { level: 1, name: "آمادگی روز اول" })).toBeVisible();
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: t.csv }).click(),
  ]);
  expect(download.suggestedFilename()).toBe("pazira-readiness.csv");
  const csv = await readFile(await download.path(), "utf8");
  expect(csv.startsWith("﻿")).toBe(true);
  expect(csv.split("\r\n").length).toBeGreaterThan(1);
});

test("a manager sees only the team reports", async ({ page }, info) => {
  test.skip(!onceOnly(info), "one project is enough");
  await signIn(page, "karimi", "/reports");
  const index = page.getByRole("navigation", { name: T.fa.all });
  await expect(index.getByRole("link")).toHaveCount(4);
  await expect(index.getByRole("link", { name: "قراردادها" })).toHaveCount(0);
});
