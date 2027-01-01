import { expect, test } from "@playwright/test";
import { at, expectAccessible, langOf, onceOnly, signIn } from "./helpers";

/**
 * The organisation's own contract template (seeded): version 1 approved by legal reviewers, version 2
 * (two remote days, named working days) waiting for review. The comparison marks the words.
 */
const TEMPLATE = "قرارداد کار موقت آریا";

const T = {
  fa: {
    compare: "مقایسه‌ی نسخه‌ها",
    version2: /نسخه‌ی ۲/,
    heading: /نسخه‌ی ۲ .* در مقایسه با نسخه‌ی ۱/,
    approve: "تأیید",
    approved: "نسخه تأیید شد",
  },
  en: {
    compare: "Compare versions",
    version2: /Version 2/,
    heading: /Version 2 .* compared with Version 1/,
    approve: "Approve",
    approved: "Version approved",
  },
};

test("two versions of a template are compared word by word, right to left", async ({ page }, info) => {
  const lang = langOf(info);
  const t = T[lang];
  await signIn(page, "sara", at(lang, "/templates"));
  await page.getByRole("link", { name: TEMPLATE, exact: true }).click();
  await expect(page.getByRole("heading", { level: 1, name: TEMPLATE })).toBeVisible();
  await page.getByRole("link", { name: t.compare }).click();
  await expect(page.getByRole("heading", { level: 1, name: t.version2 })).toBeVisible();

  const diff = page.getByRole("region", { name: t.heading });
  await expect(diff).toBeVisible();
  // «یک روز» became «دو روز»: the old word struck through, the new one inserted
  await expect(diff.locator("del", { hasText: "یک" }).first()).toBeVisible();
  await expect(diff.locator("ins", { hasText: "دو" }).first()).toBeVisible();
  await expect(diff.locator("ins", { hasText: "شنبه تا چهارشنبه" }).first()).toBeVisible();
  // a Persian contract reads right to left even on the English panel
  await expect(diff.locator("div[lang=fa]").first()).toHaveAttribute("dir", "rtl");
  await expectAccessible(page);
});

test("two independent legal reviewers approve the submitted version", async ({ page }, info) => {
  test.skip(!onceOnly(info), "changes the demo data; runs once");
  const t = T.fa;
  await signIn(page, "sara", "/templates");
  await page.getByRole("link", { name: TEMPLATE, exact: true }).click();
  await page.getByRole("link", { name: t.compare }).click();
  await expect(page.getByRole("heading", { level: 1, name: t.version2 })).toBeVisible();
  const version = new URL(page.url()).pathname;

  await signIn(page, "lawyer", version);
  await expect(page.getByRole("heading", { level: 1, name: t.version2 })).toBeVisible();
  const record = page.getByRole("button", { name: "ثبت تأیید اول", exact: true });
  const approve = page.getByRole("button", { name: t.approve, exact: true });
  await expect(record).toBeVisible();
  await expect(approve).toBeHidden();
  await expectAccessible(page);
  await record.click();
  // The separate live announcement prefixes the same title with the notification label.
  await expect(page.getByText("تأیید اول ثبت شد. تأیید بازبین دوم لازم است.", { exact: true })).toBeVisible();
  await expect(page.getByText("۱ از ۲ تأیید حقوقی", { exact: true })).toBeVisible();
  await expect(page.getByText(/شما این نسخه را تأیید کرده‌اید/)).toBeVisible();
  await expect(record).toBeHidden();
  await expect(approve).toBeHidden();

  await signIn(page, "counsel", version);
  await expect(page.getByRole("heading", { level: 1, name: t.version2 })).toBeVisible();
  await expect(page.getByText("۱ از ۲ تأیید حقوقی")).toBeVisible();
  await expect(approve).toBeVisible();
  await expectAccessible(page);
  await approve.click();
  await expect(page.getByText(t.approved, { exact: true })).toBeVisible();
  await expect(page.getByText("۲ از ۲ تأیید حقوقی", { exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByText("۲ از ۲ تأیید حقوقی", { exact: true })).toBeVisible();
  await expect(approve).toBeHidden();
});
