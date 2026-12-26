import { expect, type Page, test } from "@playwright/test";
import { MOBILE, signIn, texted } from "./helpers";

/**
 * README media (docs.yml → docs/media): the English panel in light and dark, on a desktop and a
 * phone, and one recording per main scenario of the product doc. Demo data only (make seed-demo);
 * never real people. The README shows the screenshots; names and titles in them are whatever the
 * demo data holds.
 */
const MEDIA = "../../docs/media";
/** The new hire the seed leaves closest to day one. */
const HIRE = "نیلوفر رضایی";

async function settle(page: Page) {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.waitForLoadState("networkidle");
}

test.describe("screenshots", () => {
  test.use({ viewport: { width: 1280, height: 800 }, deviceScaleFactor: 2 });

  for (const colorScheme of ["light", "dark"] as const) {
    test(`today (${colorScheme})`, async ({ page }) => {
      await page.emulateMedia({ colorScheme });
      await signIn(page, "sara", "/en/dashboard");
      await settle(page);
      await page.screenshot({ path: `${MEDIA}/screenshot-${colorScheme}.png` });
    });
  }

  test("board, file, contract, tasks and calendar", async ({ page }) => {
    await page.emulateMedia({ colorScheme: "light" });
    await signIn(page, "sara", "/en/new-hires");
    await settle(page);
    await page.screenshot({ path: `${MEDIA}/screenshot-board.png` });
    await page.getByRole("link", { name: HIRE }).click();
    await settle(page);
    await page.screenshot({ path: `${MEDIA}/screenshot-new-hire.png` });
    await page.getByRole("link", { name: "Contract", exact: true }).click();
    await settle(page);
    await page.screenshot({ path: `${MEDIA}/screenshot-contract.png` });
    await page.goto("/en/tasks");
    await settle(page);
    await page.screenshot({ path: `${MEDIA}/screenshot-tasks.png` });
    await page.goto("/en/calendar");
    await settle(page);
    await page.screenshot({ path: `${MEDIA}/screenshot-calendar.png`, fullPage: true });
  });
});

test.describe("mobile", () => {
  test.use({ viewport: { width: 412, height: 915 }, deviceScaleFactor: 2.625, isMobile: true });

  test("today and the calendar on a phone", async ({ page }) => {
    await signIn(page, "sara", "/en/dashboard");
    await settle(page);
    await page.screenshot({ path: `${MEDIA}/mobile-home.png` });
    await page.goto("/en/calendar");
    await settle(page);
    await page.screenshot({ path: `${MEDIA}/mobile-calendar.png` });
  });
});

async function keep(page: Page, name: string) {
  await page.waitForTimeout(1200); // let the final state stay on screen in the GIF
  const video = page.video();
  await page.close();
  await video?.saveAs(`test-results/videos/${name}.webm`);
}

/** Each flow saves its video as test-results/videos/<name>.webm; docs/make-gifs.sh converts it. */
test("demo-add-new-hire: HR adds a new hire and sends the portal invitation", async ({ page }) => {
  await signIn(page, "sara", "/new-hires/new");
  await page.getByLabel(/نام و نام خانوادگی/).fill("مهسا یزدانی");
  await page.getByLabel(/موبایل/).fill(`0913${String(Date.now()).slice(-7)}`); // a new number each run
  await page.getByLabel(/عنوان شغلی/).fill("کارشناس پشتیبانی");
  await page.getByRole("button", { name: "ثبت نیرو" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "مهسا یزدانی" })).toBeVisible();
  await page.getByRole("button", { name: "ارسال دعوت پرتال" }).click();
  await expect(page.getByText("دعوت فرستاده شد").first()).toBeVisible();
  await keep(page, "demo-add-new-hire");
});

test("demo-employer-signs: the CEO countersigns with a one-time code", async ({ page, request }) => {
  await signIn(page, "ceo", "/signatures");
  await page.waitForTimeout(600);
  await page.getByRole("link", { name: "بررسی و امضا" }).first().click();
  await page.getByRole("checkbox").click();
  const asked = Date.now();
  await page.getByRole("button", { name: "ارسال کد تأیید" }).click();
  await page.getByLabel("کد ۶ رقمی — 1").fill(await texted(request, MOBILE.ceo, asked));
  await page.getByRole("button", { name: "امضای قرارداد" }).click();
  await expect(page).toHaveURL(/\/signatures$/);
  await keep(page, "demo-employer-signs");
});
