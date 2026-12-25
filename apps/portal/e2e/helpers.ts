import AxeBuilder from "@axe-core/playwright";
import { type APIRequestContext, type Cookie, expect, type Page } from "@playwright/test";

/** The demo new hires `make seed-demo` signs up in Resana Core (scripts/seed_demo.py). */
export type NewHire = "niloofar" | "ali" | "samaneh" | "omid" | "nazanin";
const DOMAIN = process.env.SEED_DOMAIN ?? "pazira.localhost";
const PASSWORD = process.env.SEED_PASSWORD ?? "Pazira-Demo-Pass-2026";
const CORE = process.env.CORE_URL ?? "http://localhost:8080";
const MAILPIT = process.env.MAILPIT_URL ?? "http://localhost:8025";
/** The mobiles HR registered and the new hires verified in Resana (they sign with a texted code). */
export const MOBILE: Record<NewHire, string> = {
  niloofar: "09131234567",
  ali: "09121112233",
  samaneh: "09130000009",
  omid: "09135550112",
  nazanin: "09135550111",
};

// Each new hire's session at Resana Core, kept by this worker the way a browser keeps it: signing
// in again goes through /oauth/authorize without typing the password (Core limits password
// sign-ins per address).
const resanaSessions = new Map<NewHire, Cookie[]>();

/**
 * «Sign in with Resana» from the portal: the browser goes to Resana Core's /oauth/authorize, signs
 * in there with the seeded person's e-mail and password unless still signed in, and comes back.
 */
export async function signIn(page: Page, who: NewHire, returnTo = "/") {
  const context = page.context();
  // the browser holds one Resana session: switching person drops the last one's
  await context.clearCookies({ name: /^resana_/ });
  await context.addCookies(resanaSessions.get(who) ?? []);
  const core = new URL(CORE);
  const back = (url: URL) => url.origin !== core.origin && !url.pathname.includes("/api/auth");
  await page.goto(`api/auth/login?returnTo=${encodeURIComponent(returnTo)}`);
  await page.waitForURL((url) => url.pathname === "/signin" || back(url));
  if (new URL(page.url()).pathname === "/signin") {
    const form = page.locator('form[action="/signin"]');
    await form.locator("input[name=email]").fill(`${who}@${DOMAIN}`);
    await form.locator("input[name=password]").fill(PASSWORD);
    await form.locator("button[type=submit]").click();
    await page.waitForURL(back);
  }
  resanaSessions.set(
    who,
    (await context.cookies(CORE)).filter((cookie) => cookie.name.startsWith("resana_")),
  );
}

/**
 * The newest code Resana Core texted to `mobile` after `since` (ms): in the compose stack Core's SMS
 * provider is its e-mail-to-SMS gateway, so each SMS is a mail to 98…@sms.localhost in Mailpit.
 */
export async function texted(request: APIRequestContext, mobile: string, since: number): Promise<string> {
  const box = `98${mobile.slice(1)}@sms.localhost`;
  const latin = (text: string) => text.replace(/[۰-۹]/g, (d) => String("۰۱۲۳۴۵۶۷۸۹".indexOf(d)));
  for (let tries = 0; tries < 60; tries++) {
    const found = await (await request.get(`${MAILPIT}/api/v1/search`, { params: { query: `to:"${box}"` } })).json();
    for (const message of found.messages ?? []) {
      if (Date.parse(message.Created) < since - 1000) continue;
      const text = await (await request.get(`${MAILPIT}/api/v1/message/${message.ID}`)).json();
      const match = latin(`${text.Text ?? ""}\n${text.HTML ?? ""}`).match(/\b(\d{6})\b/);
      if (match?.[1]) return match[1];
    }
    await new Promise((resolve) => setTimeout(resolve, 500));
  }
  throw new Error(`no code reached ${box}`);
}

export async function expectAccessible(page: Page) {
  // the title is streamed with the page's metadata and can land after the content
  await expect(page).toHaveTitle(/\S/);
  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag22aa"]).analyze();
  expect(results.violations).toEqual([]);
}
