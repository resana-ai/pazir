import { expect, test } from "@playwright/test";
import fa from "../src/i18n/messages/fa.json" with { type: "json" };
import { signIn } from "./helpers";

/** «Sign in with Resana» from the portal: a new hire on a shared phone or kiosk signs out for good. */

test("signing out ends the session in the portal and at Resana", async ({ page }) => {
  await signIn(page, "nazanin");
  await page.getByRole("button", { name: fa.shell.signOut }).click();
  await page.waitForURL((url) => url.pathname === "/welcome/signed-out");
  await expect(page.getByRole("heading", { level: 1, name: fa.signedOut.title })).toBeVisible();
  await page.getByRole("link", { name: fa.signedOut.signIn }).click();
  // a fresh sign-in at Core's own page: Core's session ended too
  await page.waitForURL((url) => url.pathname === "/signin");
});

test("a callback the portal did not start is refused, without looping back to Resana", async ({ page }) => {
  await page.goto("api/auth/callback?code=forged&state=forged");
  await page.waitForURL((url) => url.pathname === "/welcome/signed-out");
  await expect(page.getByRole("heading", { level: 1, name: fa.signedOut.failedTitle })).toBeVisible();
  await expect(page.getByText(fa.signedOut.failedBody)).toBeVisible();
});

test("a session Core no longer honours goes back to sign-in", async ({ page, context, baseURL }) => {
  const portal = baseURL ?? "http://localhost:3002/welcome/";
  await context.addCookies([{ name: "pazira_portal_session", value: "not-a-session", url: portal }]);
  await page.goto("");
  await page.waitForURL((url) => url.pathname === "/signin");
});
