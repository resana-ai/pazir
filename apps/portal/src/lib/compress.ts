import { browserImages, type Decoded } from "./browser-image";

/**
 * Photos of documents are shrunk on the phone before they are sent (product doc §3 «اینترنت ضعیف»:
 * "فشرده‌سازی تصویر در دستگاه"): the longest side at most 2000 px, re-encoded as JPEG at 0.8.
 * A photo that is already small is sent as it is, and a PDF is never touched. The result is an
 * ordinary File, so the resumable upload sends its chunks exactly as before.
 */
export const MAX_SIDE = 2000;
export const JPEG_QUALITY = 0.8;
/** A photo within MAX_SIDE and under this size is sent unchanged. */
export const SMALL_BYTES = 500 * 1024;
/** Larger photos are not decoded at all (a phone could run out of memory). */
export const MAX_PHOTO_BYTES = 40 * 1024 * 1024;

const PHOTOS = ["image/jpeg", "image/png"];

/** Whether a file may be re-encoded: JPEG and PNG photos only, never a PDF. */
export function isPhoto(file: { type: string }): boolean {
  return PHOTOS.includes(file.type);
}

/** The size to draw at: the longest side at most `max`, the aspect ratio kept. */
export function fitWithin(width: number, height: number, max = MAX_SIDE): { width: number; height: number } {
  const longest = Math.max(width, height);
  if (longest <= max) return { width, height };
  const scale = max / longest;
  return { width: Math.max(1, Math.round(width * scale)), height: Math.max(1, Math.round(height * scale)) };
}

/** `card.PNG` → `card.jpg` (the bytes are JPEG after re-encoding). */
export function jpegName(name: string): string {
  return /\.(jpe?g|png)$/i.test(name) ? name.replace(/\.(jpe?g|png)$/i, ".jpg") : `${name}.jpg`;
}

/** "۴٫۲ مگابایت" / "610 KB" for the note under the file. */
export function formatBytes(bytes: number, locale: "fa" | "en"): string {
  const mb = bytes >= 1024 * 1024;
  const value = mb ? bytes / 1024 / 1024 : Math.max(1, bytes / 1024);
  const number = new Intl.NumberFormat(locale === "fa" ? "fa-IR" : "en-US", { maximumFractionDigits: mb ? 1 : 0 });
  const unit = locale === "fa" ? (mb ? "مگابایت" : "کیلوبایت") : mb ? "MB" : "KB";
  return `${number.format(value)} ${unit}`;
}

/** Whether a file is decoded at all: a photo, and not so large that a phone could run out of memory. */
export function worthDecoding(file: { type: string; size: number }): boolean {
  return isPhoto(file) && file.size <= MAX_PHOTO_BYTES;
}

/** The size to re-encode a decoded photo at, or null when it is sent as it is (already small). */
export function targetSize(
  file: { size: number },
  width: number,
  height: number,
): { width: number; height: number } | null {
  const target = fitWithin(width, height);
  const resized = target.width !== width || target.height !== height;
  return resized || file.size > SMALL_BYTES ? target : null;
}

/** The re-encoded JPEG as the file to send, or the original when re-encoding did not make it smaller. */
export function smallerOf(file: File, encoded: Blob): File {
  if (encoded.size >= file.size) return file;
  return new File([encoded], jpegName(file.name), { type: "image/jpeg", lastModified: file.lastModified });
}

/**
 * The file to upload: a large photo downscaled and re-encoded as JPEG; anything else, or anything
 * the phone cannot decode, unchanged. A re-encoded photo that is not smaller is not used.
 */
export async function compressPhoto(file: File): Promise<File> {
  if (!worthDecoding(file)) return file;
  let image: Decoded;
  try {
    image = await browserImages.decode(file);
  } catch {
    return file;
  }
  try {
    const target = targetSize(file, image.width, image.height);
    if (!target) return file;
    return smallerOf(file, await browserImages.encode(image.source, target.width, target.height, JPEG_QUALITY));
  } catch {
    return file;
  } finally {
    image.close();
  }
}
