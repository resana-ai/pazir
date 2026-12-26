import { expect, test } from "@playwright/test";
import { at, expectAccessible, langOf, onceOnly, signIn } from "./helpers";

/** Settings in sub-routes: one page per area, with a section menu that marks the current one. */
const T = {
  fa: {
    title: "تنظیمات",
    sections: "بخش‌های تنظیمات",
    tabs: ["کارفرما", "امضاکننده‌ها", "مدارک و خوانندگان", "پرتال", "وب‌هوک‌ها"],
  },
  en: {
    title: "Settings",
    sections: "Settings sections",
    tabs: ["Employer", "Signatories", "Documents and readers", "Portal", "Webhooks"],
  },
};

test("each settings area is its own page under one section menu", async ({ page }, info) => {
  const lang = langOf(info);
  const t = T[lang];
  await signIn(page, "sara", at(lang, "/settings"));
  await page.waitForURL(/\/settings\/employer$/);
  await expect(page.getByRole("heading", { level: 1, name: t.title })).toBeVisible();
  const menu = page.getByRole("navigation", { name: t.sections });
  for (const tab of t.tabs) {
    await menu.getByRole("link", { name: tab, exact: true }).click();
    await expect(menu.getByRole("link", { name: tab, exact: true })).toHaveAttribute("aria-current", "page");
    await expect(page.getByRole("heading", { level: 3 }).first()).toBeVisible();
    await expectAccessible(page);
  }
});

test("saving the employer details keeps the workplaces", async ({ page }, info) => {
  test.skip(!onceOnly(info), "changes the demo data; runs once");
  await signIn(page, "sara", "/settings/employer");
  const workplaces = page
    .getByRole("heading", { name: "محل‌های کار" })
    .locator("xpath=ancestor::*[@data-slot='card'][1]");
  await expect(workplaces.getByText("انبار کرج")).toBeVisible();
  await page.getByRole("button", { name: "ذخیره" }).click();
  await expect(page.getByText("تنظیمات ذخیره شد").first()).toBeVisible();
  await page.reload();
  await expect(workplaces.getByText("انبار کرج")).toBeVisible();
});
