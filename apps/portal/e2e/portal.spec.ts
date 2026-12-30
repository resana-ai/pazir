import { expect, test } from "@playwright/test";
import { expectAccessible, MOBILE, signIn, texted } from "./helpers";

/** The new hire's side of the seeded story: نیلوفر has a contract waiting for her signature. */
test("the home page lists the steps and the next one", async ({ page }) => {
  await signIn(page, "niloofar");
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("نیلوفر");
  await expect(page.getByRole("link", { name: /امضای قرارداد/ }).first()).toBeVisible();
  await expectAccessible(page);
});

test("my letters: what HR issued, or that nothing was issued yet", async ({ page }) => {
  await signIn(page, "niloofar", "/letters");
  await expect(page.getByRole("heading", { level: 1, name: "نامه‌های من" })).toBeVisible();
  await expect(page.getByText("هنوز نامه‌ای برایتان نیامده است.")).toBeVisible();
  await expectAccessible(page);
});

test("documents explain why each one is asked", async ({ page }) => {
  await signIn(page, "niloofar", "/documents");
  await expect(page.getByRole("heading", { level: 1, name: "مدارک" })).toBeVisible();
  await expectAccessible(page);
});

test("the contract is read to the end, then signed with a one-time code", async ({ page, request }) => {
  await signIn(page, "niloofar", "/contract");
  // isVisible() does not wait: let the streamed page arrive before reading its status
  await expect(page.getByRole("heading", { level: 1, name: "قرارداد کار", exact: true })).toBeVisible();
  test.skip(await page.getByText("منتظر امضای کارفرما").isVisible(), "signed in an earlier run of the stack");
  const contract = page.getByRole("article", { name: "قرارداد کار" });
  await contract.evaluate((element) => element.scrollTo(0, element.scrollHeight));
  await expect(page.getByText("قرارداد را تا آخر خواندید.")).toBeVisible();
  const requestCode = page.getByRole("button", { name: "ارسال کد امضا" });
  await expect(requestCode).toBeEnabled();
  await expectAccessible(page);
  const asked = Date.now();
  await requestCode.click();
  const sign = page.getByRole("button", { name: "امضای قرارداد", exact: true });
  await expect(sign).toBeDisabled();
  await page.getByLabel("کد ۶ رقمی — 1").fill(await texted(request, MOBILE.niloofar, asked));
  await expect(sign).toBeEnabled();
  await sign.click();
  await expect(page).toHaveURL(/\/welcome\/?$/);
  await expect(page.getByRole("heading", { level: 1 })).toContainText("نیلوفر");
});

/** The longest side and the size of a JPEG, read from its start-of-frame marker. */
function jpegSize(bytes: Uint8Array): { width: number; height: number } | null {
  if (bytes[0] !== 0xff || bytes[1] !== 0xd8) return null;
  let i = 2;
  while (i + 9 < bytes.length) {
    if (bytes[i] !== 0xff) return null;
    const marker = bytes[i + 1] ?? 0;
    const length = ((bytes[i + 2] ?? 0) << 8) | (bytes[i + 3] ?? 0);
    if (marker >= 0xc0 && marker <= 0xcf && ![0xc4, 0xc8, 0xcc].includes(marker)) {
      const height = ((bytes[i + 5] ?? 0) << 8) | (bytes[i + 6] ?? 0);
      const width = ((bytes[i + 7] ?? 0) << 8) | (bytes[i + 8] ?? 0);
      return { width, height };
    }
    i += 2 + length;
  }
  return null;
}

test("a large photo is shrunk on the phone before it is sent", async ({ page }) => {
  // what the phone actually sends: every chunk's size and the first bytes of the file
  await page.addInitScript(() => {
    const sent: { index: number; size: number; head?: number[] }[] = [];
    (window as unknown as { __chunks: typeof sent }).__chunks = sent;
    const original = window.fetch.bind(window);
    window.fetch = async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const match = /\/api\/uploads\/[^/]+\/chunks\/(\d+)$/.exec(url);
      if (match && init?.body instanceof Blob) {
        const index = Number(match[1]);
        const head = index === 0 ? Array.from(new Uint8Array(await init.body.slice(0, 4096).arrayBuffer())) : undefined;
        sent.push({ index, size: init.body.size, head });
      }
      return original(input, init);
    };
  });
  await signIn(page, "omid", "/documents");
  await expect(page.getByRole("heading", { level: 1, name: "مدارک" })).toBeVisible();
  const input = page.locator("input[type=file]").first();
  test.skip((await input.count()) === 0, "every document was sent in earlier runs of the stack");

  // a 3200×2400 photo, as a phone camera takes it (noise keeps the JPEG large)
  const photo = await page.evaluate(async () => {
    const canvas = document.createElement("canvas");
    canvas.width = 3200;
    canvas.height = 2400;
    const context = canvas.getContext("2d");
    if (!context) throw new Error("no canvas");
    const gradient = context.createLinearGradient(0, 0, 3200, 2400);
    gradient.addColorStop(0, "#d9c7a7");
    gradient.addColorStop(1, "#5a7fa8");
    context.fillStyle = gradient;
    context.fillRect(0, 0, 3200, 2400);
    const pixels = context.getImageData(0, 0, 3200, 2400);
    for (let i = 0; i < pixels.data.length; i += 4) {
      const noise = (Math.random() - 0.5) * 40;
      pixels.data[i] = (pixels.data[i] ?? 0) + noise;
      pixels.data[i + 1] = (pixels.data[i + 1] ?? 0) + noise;
      pixels.data[i + 2] = (pixels.data[i + 2] ?? 0) + noise;
    }
    context.putImageData(pixels, 0, 0);
    const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.95));
    if (!blob) throw new Error("no JPEG");
    const reader = new FileReader();
    const url = await new Promise<string>((resolve) => {
      reader.onload = () => resolve(String(reader.result));
      reader.readAsDataURL(blob);
    });
    return url.slice(url.indexOf(",") + 1);
  });
  const original = Buffer.from(photo, "base64");
  await input.setInputFiles({ name: "national-id.jpg", mimeType: "image/jpeg", buffer: original });
  await expect(page.getByText(/عکس روی گوشی شما از .+ به .+ کوچک شد/)).toBeVisible({ timeout: 20_000 });
  await expectAccessible(page);

  await page.getByRole("button", { name: "ارسال", exact: true }).click();
  await expect(page.getByText("مدرک رسید و برای بررسی رفت").first()).toBeVisible({ timeout: 30_000 });

  const chunks = await page.evaluate(
    () => (window as unknown as { __chunks: { index: number; size: number; head?: number[] }[] }).__chunks,
  );
  const sent = chunks.reduce((total, chunk) => total + chunk.size, 0);
  expect(sent).toBeGreaterThan(0);
  expect(sent).toBeLessThan(original.length);
  const size = jpegSize(Uint8Array.from(chunks.find((chunk) => chunk.index === 0)?.head ?? []));
  expect(size).not.toBeNull();
  expect(Math.max(size?.width ?? 0, size?.height ?? 0)).toBe(2000);
});
