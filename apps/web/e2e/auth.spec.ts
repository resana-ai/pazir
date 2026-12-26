import { expect, test } from "@playwright/test";
import fa from "../src/i18n/messages/fa.json" with { type: "json" };
import { signIn } from "./helpers";

/** «Sign in with Resana» against Resana Core itself: sign-out and the sign-ins the panel refuses. */

test("signing out ends the session in the panel and at Resana", async ({ page }, info) => {
  test.skip(info.project.name !== "desktop-fa", "one browser is enough for the session's end");
  await signIn(page, "owner", "/dashboard");
  await page.getByRole("button", { name: fa.shell.account }).click();
  await page.getByRole("menuitem", { name: fa.shell.signOut }).click();
  // Core ends its session and sends the browser back to the panel's home
  await page.waitForURL((url) => url.port === "3000" && url.pathname === "/");
  await page.goto("/dashboard");
  // a fresh sign-in at Core's own page: Core's session ended too
  await page.waitForURL((url) => url.pathname === "/signin");
});

test("a callback the panel did not start is refused, and says so", async ({ page }) => {
  await page.goto("/api/auth/callback?code=forged&state=forged");
  await expect(page).toHaveURL(/auth=failed/);
  await expect(page.getByText(fa.home.signInFailed)).toBeVisible();
  await page.goto("/dashboard");
  await page.waitForURL((url) => url.pathname === "/signin");
});

test("a session Core no longer honours goes back to sign-in", async ({ page, context, baseURL }) => {
  await context.addCookies([
    { name: "pazira_session", value: "not-a-session", url: baseURL ?? "http://localhost:3000" },
  ]);
  await page.goto("/new-hires");
  await page.waitForURL((url) => url.pathname === "/signin");
});
