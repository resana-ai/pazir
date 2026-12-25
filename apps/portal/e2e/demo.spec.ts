import { expect, test } from "@playwright/test";
import { MOBILE, signIn, texted } from "./helpers";

/** README media for the portal: phone screenshots and the signing GIF (demo data only). */
const MEDIA = "../../docs/media";

test("portal screenshots", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "light", reducedMotion: "reduce" });
  await signIn(page, "ali");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("علی");
  await page.waitForLoadState("networkidle");
  await page.screenshot({ path: `${MEDIA}/portal-home.png` });
  await page.goto("documents");
  await expect(page.getByRole("heading", { level: 1, name: "مدارک" })).toBeVisible();
  await page.waitForLoadState("networkidle");
  await page.screenshot({ path: `${MEDIA}/portal-documents.png` });
});

test("demo-new-hire-signs: the new hire reads and signs the contract on the phone", async ({ page, request }) => {
  await signIn(page, "niloofar", "/contract");
  const contract = page.getByRole("article", { name: "قرارداد کار" });
  await contract.evaluate((element) => element.scrollTo({ top: element.scrollHeight, behavior: "smooth" }));
  await page.waitForTimeout(800);
  const asked = Date.now();
  await page.getByRole("button", { name: "ارسال کد امضا" }).click();
  await page.getByLabel("کد ۶ رقمی — 1").fill(await texted(request, MOBILE.niloofar, asked));
  await page.getByRole("button", { name: "امضای قرارداد" }).click();
  await expect(page).toHaveURL(/\/welcome\/?$/);
  await page.waitForTimeout(1200);
  const video = page.video();
  await page.close();
  await video?.saveAs("test-results/videos/demo-new-hire-signs.webm");
});
