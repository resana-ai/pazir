import { readFile } from "node:fs/promises";
import { expect, type Page, test } from "@playwright/test";
import fa from "../src/i18n/messages/fa.json" with { type: "json" };
import { at, expectAccessible, langOf, onceOnly, type Person, signIn } from "./helpers";

/**
 * Letters: Resana's reviewed letters, the organisation's own wording through legal review, and
 * the probation outcome letter HR issues once both decision makers agree.
 */
const T = {
  fa: {
    title: "نامه‌ها",
    kinds: [
      "نامه‌ی خوش‌آمد",
      "تأیید دوره‌ی آزمایشی",
      "عدم تأیید دوره‌ی آزمایشی",
      "تمدید دوره‌ی آزمایشی",
      "صورت‌جلسه‌ی تحویل تجهیزات",
    ],
    showText: "نمایش متن",
  },
  en: {
    title: "Letters",
    kinds: ["Welcome letter", "Probation passed", "Probation not passed", "Probation extended", "Equipment receipt"],
    showText: "Show the text",
  },
};

test("every kind of letter is listed with its reviewed text", async ({ page }, info) => {
  const lang = langOf(info);
  const t = T[lang];
  await signIn(page, "sara", at(lang, "/letters"));
  await expect(page.getByRole("heading", { level: 1, name: t.title })).toBeVisible();
  for (const kind of t.kinds) await expect(page.getByRole("heading", { name: kind, exact: true })).toBeVisible();
  await page.getByText(t.showText).first().click();
  // Resana's letters are Persian: they read right to left on the English panel too
  await expect(page.locator("p[lang=fa][dir=rtl]").first()).toBeVisible();
  await expectAccessible(page);
});

function card(page: Page, kind: string) {
  return page.getByRole("listitem").filter({ has: page.getByRole("heading", { name: kind, exact: true }) });
}

test("HR writes their own welcome letter and the legal reviewer approves it", async ({ page }, info) => {
  test.skip(!onceOnly(info), "changes the demo data; runs once");
  const own = `نامه‌ی خوش‌آمد آریا ${String(Date.now()).slice(-5)}`;
  await signIn(page, "sara", "/letters");
  const welcome = card(page, "نامه‌ی خوش‌آمد");
  const write = welcome.getByRole("button", { name: fa.letters.write });
  await expect(welcome.getByText("نمایش متن").first()).toBeVisible(); // the list has loaded
  const open = welcome
    .getByText(fa.status.version.draft, { exact: true })
    .or(welcome.getByText(fa.status.version.in_review, { exact: true }));
  test.skip(await open.first().isVisible(), "a draft from an earlier run is still open");
  await write.click();
  const dialog = page.getByRole("dialog", { name: fa.letters.writeTitle });
  await dialog.getByLabel("عنوان").fill(own);
  await expectAccessible(page);
  await dialog.getByRole("button", { name: "ذخیره" }).click();
  await expect(page.getByText("پیش‌نویس ذخیره شد").first()).toBeVisible();
  const mine = welcome.getByRole("listitem").filter({ hasText: own });
  await mine.getByRole("button", { name: fa.letters.submit }).click();
  await expect(page.getByText(fa.letters.submitted).first()).toBeVisible();

  await signIn(page, "lawyer", "/letters");
  await card(page, "نامه‌ی خوش‌آمد")
    .getByRole("listitem")
    .filter({ hasText: own })
    .getByRole("button", { name: "تأیید" })
    .click();
  await expect(page.getByText(fa.letters.approved, { exact: true })).toBeVisible();
  // Verify the saved version in a new request, including the title HR submitted.
  await page.reload();
  await expect(mine.getByText(fa.status.version.approved, { exact: true })).toBeVisible();
  await expect(card(page, "نامه‌ی خوش‌آمد").getByText(/در حال استفاده: نسخه‌ی .+ شما/)).toBeVisible();
});

async function decide(page: Page, person: Person, review: string) {
  await signIn(page, person, review);
  await page.getByRole("button", { name: "ثبت تصمیم" }).click();
  const dialog = page.getByRole("alertdialog");
  await expect(dialog.getByLabel("تصمیم")).toHaveValue("confirm");
  await dialog.getByRole("button", { name: "تأیید" }).click();
  await expect(page.getByText("تصمیم ثبت شد").first()).toBeVisible();
}

test("after both decision makers agree, HR issues the probation letter and downloads the file", async ({
  page,
}, info) => {
  test.skip(!onceOnly(info), "changes the demo data; runs once");
  await signIn(page, "sara", "/probation");
  await page.getByRole("link", { name: "سمانه کاظمی" }).click();
  await expect(page.getByRole("heading", { name: "تصمیم", exact: true })).toBeVisible(); // loaded
  const review = new URL(page.url()).pathname;
  if (await page.getByRole("button", { name: "ثبت تصمیم" }).isVisible()) {
    await decide(page, "sara", review); // people operations
    await decide(page, "karimi", review); // the manager: the decision is now final
    await signIn(page, "sara", review);
  }
  await expect(page.getByRole("heading", { name: "نامه‌ی نتیجه", exact: true })).toBeVisible();
  const issued = page.getByRole("link", { name: fa.letters.personnelFile });
  if (!(await issued.isVisible())) {
    await expect(page.getByText(fa.letters.issueHint, { exact: true })).toBeVisible();
    await page.getByRole("button", { name: "صدور نامه" }).click();
    await expect(page.getByRole("article", { name: "نامه صادر و در پرتال منتشر شد" })).toBeVisible();
  }
  await expect(issued).toBeVisible();
  await expectAccessible(page);

  const [download] = await Promise.all([page.waitForEvent("download"), issued.click()]);
  expect(download.suggestedFilename()).toMatch(/\.zip$/);
  const zip = await readFile(await download.path());
  expect(zip.subarray(0, 2).toString("latin1")).toBe("PK");
});
