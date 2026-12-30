import { readFile } from "node:fs/promises";
import { expect, test } from "@playwright/test";
import { at, expectAccessible, langOf, onceOnly, signIn } from "./helpers";

/** The team calendar: a Jalali month of first days, deadlines, check-ins and tasks due. */
const T = {
  fa: {
    title: "تقویم",
    table: /^تقویم /,
    next: "ماه بعد",
    thisMonth: "این ماه",
    filter: "چه چیزهایی نمایش داده شود",
    all: "همه",
    tasks: /^مهلت کارها/,
    download: "افزودن به تقویم من",
    week: "هفته‌ی پیش رو",
    open: "تقویم کامل",
  },
  en: {
    title: "Calendar",
    table: /^Calendar of /,
    next: "Next month",
    thisMonth: "This month",
    filter: "What to show",
    all: "All",
    tasks: /^Tasks due/,
    download: "Add to my calendar",
    week: "The week ahead",
    open: "Open the calendar",
  },
};

test("the calendar shows a month, moves to the next one and filters by kind", async ({ page }, info) => {
  const lang = langOf(info);
  const t = T[lang];
  await signIn(page, "sara", at(lang, "/calendar"));
  await expect(page.getByRole("heading", { level: 1, name: t.title })).toBeVisible();
  const table = page.getByRole("table", { name: t.table });
  await expect(table.getByRole("columnheader")).toHaveCount(7);
  await expect(table.locator('td[aria-current="date"]')).toHaveCount(1);
  const filter = page.getByRole("navigation", { name: t.filter });
  await expect(filter.getByRole("link", { name: t.all, exact: true })).toHaveAttribute("aria-current", "true");
  await expectAccessible(page);

  await page.getByRole("link", { name: t.next, exact: true }).click();
  await page.waitForURL(/month=\d{4}-\d{2}/);
  await expect(page.getByRole("link", { name: t.thisMonth, exact: true })).toBeVisible();

  await filter.getByRole("link", { name: t.tasks }).click();
  await page.waitForURL(/kinds=tasks_due/);
  await expect(filter.getByRole("link", { name: t.tasks })).toHaveAttribute("aria-current", "true");
  await expect(page.getByRole("link", { name: t.download })).toHaveAttribute("href", /kinds=tasks_due/);
  await expectAccessible(page);
});

test("the dashboard shows the week ahead and leads to the calendar", async ({ page }, info) => {
  const lang = langOf(info);
  const t = T[lang];
  await signIn(page, "sara", at(lang, "/dashboard"));
  const week = page.getByRole("navigation", { name: t.week, exact: true });
  await expect(week).toBeVisible();
  await expect(week.getByRole("link")).toHaveCount(3);
  await expect(week.locator('a[aria-current="true"]')).toHaveCount(1);
  await expect(page.locator('li[data-day][aria-current="date"]')).toHaveCount(1);
  await expect(page.locator("li[data-day]")).toHaveCount(7);
  await page.getByRole("link", { name: t.open, exact: true }).click();
  await expect(page.getByRole("heading", { level: 1, name: t.title })).toBeVisible();
});

test("the month downloads as an .ics file for a calendar application", async ({ page }, info) => {
  test.skip(!onceOnly(info), "one project is enough for the download");
  await signIn(page, "sara", "/calendar");
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("link", { name: T.fa.download }).click(),
  ]);
  expect(download.suggestedFilename()).toMatch(/^pazira-\d{4}-\d{2}-\d{2}-\d{4}-\d{2}-\d{2}\.ics$/);
  const ics = await readFile(await download.path(), "utf8");
  expect(ics.startsWith("BEGIN:VCALENDAR")).toBe(true);
  expect(ics).toContain("X-WR-CALNAME:تقویم پذیرا");
});
