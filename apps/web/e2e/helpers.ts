import AxeBuilder from "@axe-core/playwright";
import { type APIRequestContext, type Cookie, expect, type Page, type TestInfo } from "@playwright/test";

/** The demo staff `make seed-demo` signs up in Resana Core (scripts/seed_demo.py). */
export type Person = "owner" | "sara" | "karimi" | "hamed" | "javad" | "lawyer" | "counsel" | "ceo";
const DOMAIN = process.env.SEED_DOMAIN ?? "pazira.localhost";
const PASSWORD = process.env.SEED_PASSWORD ?? "Pazira-Demo-Pass-2026";
const CORE = process.env.CORE_URL ?? "http://localhost:8080";
const MAILPIT = process.env.MAILPIT_URL ?? "http://localhost:8025";
/** The mobiles the seed verified in Resana for the people who sign with a code Core texts them. */
export const MOBILE = { ceo: "09121000001" } as const;

// Each person's session at Resana Core, kept by this worker the way a browser keeps it: a test
// that signs in again goes through /oauth/authorize without typing the password (Core limits
// password sign-ins per address, and every test here comes from one).
const resanaSessions = new Map<Person, Cookie[]>();

/**
 * «Sign in with Resana» as a person would: the panel sends the browser to Resana Core's
 * /oauth/authorize; Core shows its own sign-in page unless the person is still signed in there, and
 * the e-mail and password of a seeded person bring the browser back to the panel with a session.
 */
export async function signIn(page: Page, who: Person, returnTo = "/dashboard") {
  const context = page.context();
  // the browser holds one Resana session: switching person drops the last one's
  await context.clearCookies({ name: /^resana_/ });
  await context.addCookies(resanaSessions.get(who) ?? []);
  const core = new URL(CORE);
  const back = (url: URL) => url.origin !== core.origin && !url.pathname.startsWith("/api/auth");
  await page.goto(`/api/auth/login?returnTo=${encodeURIComponent(returnTo)}`);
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
  // During a tab change each new block fades in separately. Measure its final contrast.
  await page.evaluate(async () => {
    await document.fonts.ready;
  });
  await page.waitForFunction(
    () =>
      !document
        .getAnimations()
        .some(
          (animation) =>
            animation instanceof CSSAnimation &&
            animation.animationName === "rise-in" &&
            (animation.pending || animation.playState === "running"),
        ),
  );
  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag22aa"]).analyze();
  expect(results.violations).toEqual([]);
}

export type Lang = "fa" | "en";

/** The panel's language in a project: desktop-en reads the English pages under /en, the rest Persian. */
export function langOf(info: TestInfo): Lang {
  return info.project.name.endsWith("-en") ? "en" : "fa";
}

/** A panel path in a language (Persian is the default and has no prefix). */
export function at(lang: Lang, path: string): string {
  return lang === "en" ? `/en${path}` : path;
}

/** Runs only in one project: for steps that change the demo data, so they happen once per run. */
export function onceOnly(info: TestInfo): boolean {
  return info.project.name === "desktop-fa";
}
