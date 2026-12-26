import { expect, type Page, test } from "@playwright/test";
import { at, expectAccessible, type Lang, langOf, onceOnly, signIn } from "./helpers";

/**
 * Bulk contract send for line staff (seeded: امید توکلی and نازنین فرهادی, contracts approved):
 * choose, preview the full list with every check, confirm once, then watch each result arrive
 * from the journeys worker. Every project previews نازنین's contract; only desktop-fa sends
 * امید's, so the projects never take each other's contracts away.
 */
const T = {
  fa: {
    open: "ارسال گروهی قرارداد",
    empty: "قرارداد تأییدشده‌ای منتظر ارسال نیست",
    selectAll: "انتخاب همه‌ی قراردادهای آماده",
    preview: "پیش‌نمایش ۱ قرارداد",
    status: "ارسال گروهی",
    checkList: "فهرست را بررسی و یک بار تأیید کنید",
    send: "ارسال ۱ قرارداد",
    confirm: "تأیید",
    queued: "تأیید شد؛ ارسال در پس‌زمینه انجام می‌شود",
    sent: "فرستاده شد",
  },
  en: {
    open: "Send contracts in bulk",
    empty: "No approved contract is waiting to be sent",
    selectAll: "Select every contract that is ready",
    preview: "Preview 1 contract",
    status: "Bulk send",
    checkList: "Check the list, then confirm it once",
    send: "Send 1 contract",
    confirm: "Confirm",
    queued: "Confirmed; sending in the background",
    sent: "Sent",
  },
};

/** Opens the bulk send page and leaves only `name` selected; false when that contract is gone. */
async function choose(page: Page, lang: Lang, name: string): Promise<boolean> {
  const t = T[lang];
  await signIn(page, "sara", at(lang, "/new-hires"));
  await page.getByRole("link", { name: t.open }).click();
  await expect(page.getByRole("heading", { level: 1, name: t.open })).toBeVisible();
  const all = page.getByRole("checkbox", { name: t.selectAll });
  await expect(all.or(page.getByText(t.empty))).toBeVisible(); // the list has loaded
  await expectAccessible(page);
  const row = page.getByRole("checkbox", { name, exact: true });
  if (!(await row.isVisible())) return false;
  await expect(all).toHaveAttribute("aria-checked", "false");
  await expect(row).not.toBeChecked();
  await row.click();
  await expect(row).toBeChecked();
  return true;
}

test("chosen contracts are previewed as one list with every check", async ({ page }, info) => {
  const lang = langOf(info);
  const t = T[lang];
  test.skip(!(await choose(page, lang, "نازنین فرهادی")), "her contract went out in an earlier run");
  await page.getByRole("button", { name: t.preview }).click();
  await page.waitForURL(/\/bulk\/[\w-]+$/);
  await expect(page.getByRole("heading", { level: 1, name: t.status })).toBeVisible();
  const recipients = page.getByRole("table");
  await expect(recipients.getByRole("link", { name: "نازنین فرهادی" })).toBeVisible();
  await expect(recipients.getByRole("link", { name: "امید توکلی" })).toHaveCount(0);
  await expect(page.getByText(t.checkList)).toBeVisible();
  await expect(page.getByRole("button", { name: t.send })).toBeVisible();
  await expectAccessible(page);
  await page.getByRole("link", { name: lang === "fa" ? "ویرایش گیرندگان" : "Edit recipients" }).click();
  await expect(page.getByRole("checkbox", { name: "نازنین فرهادی" })).toBeChecked();
  await expect(page.locator('input[name="contract_ids"]')).toHaveCount(1);
});

test("HR confirms the list once and watches each result arrive", async ({ page }, info) => {
  test.skip(!onceOnly(info), "sends a contract; runs once");
  const t = T.fa;
  test.skip(!(await choose(page, "fa", "امید توکلی")), "his contract went out in an earlier run");
  await page.getByRole("button", { name: t.preview }).click();
  await page.waitForURL(/\/bulk\/[\w-]+$/);
  await page.getByRole("button", { name: t.send }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: t.confirm }).click();
  await expect(page.getByText(t.queued).first()).toBeVisible();
  // the journeys worker sends it within a housekeeping round; the page refreshes by itself
  const row = page.getByRole("table").getByRole("row").filter({ hasText: "امید توکلی" });
  await expect(row.getByText(t.sent)).toBeVisible({ timeout: 45_000 });
  await expect(page.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "100");
  await expectAccessible(page);
});
