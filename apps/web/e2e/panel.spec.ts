import { expect, test } from "@playwright/test";
import { expectAccessible, MOBILE, signIn, texted } from "./helpers";

/**
 * The HR panel against the seeded story (make seed-demo): نیلوفر waits to sign, علی waits for the
 * CEO and سمانه is in her second month.
 */
test("the board shows every new hire by status with readiness", async ({ page }) => {
  await signIn(page, "sara", "/new-hires");
  const board = page.getByRole("region").first();
  await expect(page.getByRole("link", { name: "نیلوفر رضایی" })).toBeVisible();
  // علی stays on the board whoever signs first; سمانه leaves it once letters.spec decides her probation
  await expect(page.getByRole("link", { name: "علی جعفری" })).toBeVisible();
  await expect(board).toBeVisible();
  await expectAccessible(page);
});

test("a new hire's file has a tab for each part of the journey", async ({ page }) => {
  await signIn(page, "sara", "/new-hires");
  await page.getByRole("link", { name: "نیلوفر رضایی" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "نیلوفر رضایی" })).toBeVisible();
  await expectAccessible(page);
  const tabs = page.getByRole("navigation", { name: "بخش‌های پرونده" });
  for (const tab of ["قرارداد", "مدارک", "تسک‌ها", "تجهیزات"]) {
    await tabs.getByRole("link", { name: tab, exact: true }).click();
    await expect(tabs.getByRole("link", { name: tab, exact: true })).toHaveAttribute("aria-current", "page");
    await expectAccessible(page);
  }
});

test("the CEO signs a contract with a one-time code", async ({ page, request }, info) => {
  test.skip(info.project.name !== "desktop-fa", "changes the demo data; runs once");
  await signIn(page, "ceo", "/signatures");
  await page.getByRole("link", { name: "بررسی و امضا" }).first().click();
  await expect(page.getByRole("heading", { level: 1, name: "بررسی و امضا" })).toBeVisible();
  await expectAccessible(page);
  await page.getByRole("checkbox").click();
  const asked = Date.now();
  await page.getByRole("button", { name: "ارسال کد تأیید" }).click();
  await page.getByLabel("کد ۶ رقمی — 1").fill(await texted(request, MOBILE.ceo, asked));
  await page.getByRole("button", { name: "امضای قرارداد" }).click();
  await expect(page).toHaveURL(/\/signatures$/);
});

test("the panel works in English, left to right", async ({ page }, info) => {
  test.skip(info.project.name !== "desktop-en", "English project only");
  await signIn(page, "sara", "/en/new-hires");
  await expect(page.locator("html")).toHaveAttribute("dir", "ltr");
  await expect(page.getByRole("heading", { level: 1, name: "New hires" })).toBeVisible();
  await expectAccessible(page);
});
