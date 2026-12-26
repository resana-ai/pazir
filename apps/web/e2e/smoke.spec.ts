import { expect, test } from "@playwright/test";
import { expectAccessible, signIn } from "./helpers";

test("landing page is RTL, accessible and leads to sign-in", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expectAccessible(page);
});

test("people operations land on today's overview", async ({ page }) => {
  await signIn(page, "sara");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expectAccessible(page);
});
