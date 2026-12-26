import { expect, test } from "@playwright/test";
import { at, expectAccessible, langOf, onceOnly, signIn } from "./helpers";

/**
 * The organisation's own contract template (seeded): version 1 approved by the lawyer, version 2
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

test("the legal reviewer approves the version under review", async ({ page }, info) => {
  test.skip(!onceOnly(info), "changes the demo data; runs once");
  const t = T.fa;
  await signIn(page, "sara", "/templates");
  await page.getByRole("link", { name: TEMPLATE, exact: true }).click();
  await page.getByRole("link", { name: t.compare }).click();
  await expect(page.getByRole("heading", { level: 1, name: t.version2 })).toBeVisible();
  const version = new URL(page.url()).pathname;

  await signIn(page, "lawyer", version);
  await expect(page.getByRole("heading", { level: 1, name: t.version2 })).toBeVisible();
  const approve = page.getByRole("button", { name: t.approve, exact: true });
  test.skip(!(await approve.isVisible()), "approved in an earlier run of the stack");
  await expectAccessible(page);
  await approve.click();
  await expect(page.getByText(t.approved).first()).toBeVisible();
  await expect(approve).toBeHidden();
});
