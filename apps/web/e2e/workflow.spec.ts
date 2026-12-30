import { expect, test } from "@playwright/test";

test("the product tour supports keyboard pinning and reduced motion", async ({ page }) => {
  await page.goto("/");
  const scene = page.locator(".product-scene");
  const part = scene.locator('button[data-pin="2"]');
  await part.hover();
  await expect(page.locator(".workflow")).toHaveAttribute("data-active", "2");
  await part.click();
  await page.mouse.move(0, 0);
  await expect(part).toHaveAttribute("aria-pressed", "true");
  await part.press("Escape");
  await expect(part).toHaveAttribute("aria-pressed", "false");
  await part.press("Space");
  await expect(part).toHaveAttribute("aria-pressed", "true");
  await expect(scene.locator(".motion-toggle")).toHaveCount(0);
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});

test("a new visitor can find product help and keep their theme", async ({ page, hasTouch }) => {
  await page.emulateMedia({ colorScheme: "light" });
  await page.goto("/en");
  const root = page.locator("html");
  await expect(root).toHaveAttribute("data-theme", "dark");
  const summary = page.locator(".public-nav summary");
  await summary.click();
  for (const section of ["handbook", "workflows", "events", "api"]) {
    await expect(page.locator(`.nav-options a[href="/reference/index.html?lang=en&section=${section}"]`)).toHaveCount(
      1,
    );
  }
  await page.keyboard.press("Escape");
  await expect(page.locator(".nav-options")).toBeHidden();
  await expect(summary).toBeFocused();

  const theme = page.locator(".public-tools button");
  const light = page.getByRole("menuitemradio", { name: "Light", exact: true });
  await theme.press("Enter");
  await expect(light).toBeFocused();
  await light.press("Escape");
  await expect(theme).toBeFocused();
  await expect(root).toHaveAttribute("data-theme", "dark");

  if (hasTouch) {
    await theme.tap();
    await light.tap();
  } else {
    await theme.click();
    await light.click();
  }
  await expect(root).toHaveAttribute("data-theme", "light");
  const guide = page.locator(".public-nav .docs-link");
  if (await guide.isVisible()) {
    await guide.click();
  } else {
    if (hasTouch) await summary.tap();
    else await summary.click();
    await expect(page.getByRole("menu", { includeHidden: true })).toHaveCount(0);
    await expect(summary).toBeFocused();
    const docs = page.locator('.nav-options a[href$="/docs"]');
    await expect(docs).toBeVisible();
    if (hasTouch) await docs.tap();
    else await docs.click();
  }
  await page.locator(".guide-search input").fill("API");
  await page.locator('.guide-index a[href="#resource-map"]').click();
  // Cache Components keeps the previous route mounted but hidden.
  const currentResources = page.locator("#resource-map:visible");
  await expect(currentResources).toBeInViewport();
  await expect(currentResources.locator('ol a[href="/reference/index.html?lang=en&section=api"]')).toHaveCount(1);
  await page.locator("#support summary").click();
  await expect(page.locator("#support p")).toBeVisible();
  await expect(root).toHaveAttribute("data-theme", "light");
});

test("all three resource illustrations lead to the localized guide sections", async ({ page }) => {
  for (const route of ["/", "/docs"]) {
    await page.goto(route);
    const hub = page.locator("#resource-map");
    await expect(hub).toHaveCount(1);
    await expect(hub).toHaveAttribute("dir", "rtl");
    for (const section of ["handbook", "workflows", "api"]) {
      const href = "/reference/index.html?lang=fa&section=" + section;
      const pieces = hub.locator(`g.iso-piece[data-part="${section}"]:visible`);
      await expect(pieces.first()).toBeVisible();
      await expect(hub.locator(`a[href="${href}"]`)).toHaveCount(2);
      await expect(hub.locator(`ol a[href="${href}"]`)).toBeVisible();
      await expect(hub.locator(`a[data-pin="${section}"][href="${href}"]`)).toBeVisible();
    }
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  }
});
