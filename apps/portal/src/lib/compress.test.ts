import { describe, expect, it } from "vitest";
import {
  compressPhoto,
  fitWithin,
  formatBytes,
  isPhoto,
  jpegName,
  MAX_PHOTO_BYTES,
  MAX_SIDE,
  SMALL_BYTES,
  smallerOf,
  targetSize,
  worthDecoding,
} from "./compress";

// Decoding and drawing are the browser's: e2e/portal.spec.ts shrinks a camera-sized photo in
// Chromium and checks what the phone sent. Here, the decisions around them.

const file = (bytes: number, name: string, type: string) =>
  new File([new Uint8Array(bytes)], name, { type, lastModified: 1_700_000_000_000 });

describe("shrinking photos on the phone", () => {
  it("fits the longest side within 2000 px and keeps the aspect ratio", () => {
    expect(fitWithin(4000, 3000)).toEqual({ width: 2000, height: 1500 });
    expect(fitWithin(3000, 4000)).toEqual({ width: 1500, height: 2000 });
    expect(fitWithin(1200, 800)).toEqual({ width: 1200, height: 800 });
    expect(fitWithin(9000, 1)).toEqual({ width: MAX_SIDE, height: 1 });
  });

  it("names the result as a JPEG and words sizes", () => {
    expect(jpegName("card.PNG")).toBe("card.jpg");
    expect(jpegName("scan.jpeg")).toBe("scan.jpg");
    expect(jpegName("photo")).toBe("photo.jpg");
    expect(formatBytes(4.25 * 1024 * 1024, "en")).toBe("4.3 MB");
    expect(formatBytes(610 * 1024, "en")).toBe("610 KB");
    expect(formatBytes(100, "en")).toBe("1 KB");
    expect(formatBytes(2 * 1024 * 1024, "fa")).toBe("۲ مگابایت");
    expect(isPhoto({ type: "image/png" })).toBe(true);
    expect(isPhoto({ type: "application/pdf" })).toBe(false);
  });

  it("decodes photos only, and none too large to decode safely", () => {
    expect(worthDecoding({ type: "image/jpeg", size: 3_000_000 })).toBe(true);
    expect(worthDecoding({ type: "application/pdf", size: 5_000_000 })).toBe(false);
    expect(worthDecoding({ type: "image/jpeg", size: MAX_PHOTO_BYTES + 1 })).toBe(false);
  });

  it("re-encodes a photo that is too wide or too heavy, and leaves a small one", () => {
    expect(targetSize({ size: 3_000_000 }, 4032, 3024)).toEqual({ width: 2000, height: 1500 });
    expect(targetSize({ size: SMALL_BYTES + 1 }, 1500, 1000)).toEqual({ width: 1500, height: 1000 });
    expect(targetSize({ size: SMALL_BYTES }, 1500, 1000)).toBeNull();
  });

  it("sends the JPEG only when it is smaller, with the photo's date", () => {
    const photo = file(800_000, "national-id.png", "image/png");
    const shrunk = smallerOf(photo, new Blob([new Uint8Array(600_000)], { type: "image/jpeg" }));
    expect(shrunk.name).toBe("national-id.jpg");
    expect(shrunk.type).toBe("image/jpeg");
    expect(shrunk.size).toBe(600_000);
    expect(shrunk.lastModified).toBe(photo.lastModified);
    expect(smallerOf(photo, new Blob([new Uint8Array(900_000)]))).toBe(photo);
  });

  it("sends a PDF, a huge photo or one the browser cannot decode as it is", async () => {
    const pdf = file(5 * 1024 * 1024, "contract.pdf", "application/pdf");
    expect(await compressPhoto(pdf)).toBe(pdf);
    const huge = file(MAX_PHOTO_BYTES + 1, "huge.jpg", "image/jpeg");
    expect(await compressPhoto(huge)).toBe(huge);
    // these bytes are no image, and this browser (jsdom) decodes none
    const broken = file(3_000_000, "degree.jpg", "image/jpeg");
    expect(await compressPhoto(broken)).toBe(broken);
  });
});
