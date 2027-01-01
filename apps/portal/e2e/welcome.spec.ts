import { expect, test } from "@playwright/test";
import en from "../src/i18n/messages/en.json" with { type: "json" };
import fa from "../src/i18n/messages/fa.json" with { type: "json" };

const code = "demo-invitation-code";

for (const locale of ["fa", "en"] as const) {
  const t = locale === "fa" ? fa : en;
  const prefix = locale === "fa" ? "" : "/en";
  const base = "/welcome" + prefix;

  test(`the ${locale} invitation shows the next step without a session`, async ({ page }) => {
    await page.goto(`${base}/${code}`);
    await expect(page.locator("html")).toHaveAttribute("lang", locale);
    await expect(page.locator("html")).toHaveAttribute("dir", locale === "fa" ? "rtl" : "ltr");
    const main = page.getByRole("main");
    await expect(main.getByRole("heading", { name: t.claim.title, level: 1 })).toBeVisible();
    await expect(main.getByText(t.claim.body)).toBeVisible();
    await expect(main.getByRole("link", { name: t.claim.continue })).toHaveAttribute(
      "href",
      `/welcome/api/auth/login?returnTo=${encodeURIComponent(prefix + "/" + code)}`,
    );
    await expect(main.getByText(t.claim.failed)).toHaveCount(0);
    await expect(main.getByRole("button")).toHaveCount(0);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  });

  test(`the ${locale} portal explains a broken invitation and an interrupted sign-in`, async ({ page }) => {
    const main = page.getByRole("main");
    await page.goto(base + "/short");
    await expect(main.getByText(t.claim.failed)).toBeVisible();
    await expect(main.getByRole("link", { name: t.claim.continue })).toHaveCount(0);

    await page.goto(base + "/signed-out");
    await expect(main.getByRole("heading", { level: 1, name: t.signedOut.title })).toBeVisible();
    await expect(main.getByText(t.signedOut.body)).toBeVisible();
    await page.goto(base + "/signed-out?auth=failed");
    await expect(main.getByRole("heading", { level: 1, name: t.signedOut.failedTitle })).toBeVisible();
    await expect(main.getByText(t.signedOut.failedBody)).toBeVisible();
    await expect(main.getByRole("link", { name: t.signedOut.signIn })).toHaveAttribute(
      "href",
      "/welcome/api/auth/login?returnTo=" + (prefix || "/"),
    );
  });
}

test("switching language retains the invitation and explains the last failed attempt", async ({ page }) => {
  await page.goto(`/welcome/${code}?failed=1`);
  await expect(page.getByText(fa.claim.failed)).toBeVisible();
  await page.getByRole("banner").getByRole("button").click();
  await page.getByRole("menuitem", { name: "English" }).click();
  await expect(page).toHaveURL(/\/welcome\/en\/demo-invitation-code\?failed=1$/);
  await expect(page.getByText(en.claim.failed)).toBeVisible();
  await expect(page.getByRole("link", { name: en.claim.continue })).toHaveAttribute(
    "href",
    `/welcome/api/auth/login?returnTo=${encodeURIComponent("/en/" + code)}`,
  );
});
