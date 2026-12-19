export interface Decoded {
  width: number;
  height: number;
  source: CanvasImageSource;
  close: () => void;
}

interface Toolkit {
  decode: (file: Blob) => Promise<Decoded>;
  encode: (source: CanvasImageSource, width: number, height: number, quality: number) => Promise<Blob>;
}

function paint(
  context: CanvasRenderingContext2D | OffscreenCanvasRenderingContext2D | null,
  source: CanvasImageSource,
  width: number,
  height: number,
) {
  if (!context) throw new Error("canvas 2d is not available");
  // a transparent PNG becomes a white page rather than a black one
  context.fillStyle = "#fff";
  context.fillRect(0, 0, width, height);
  context.drawImage(source, 0, 0, width, height);
}

/**
 * Decoding and drawing a photo with the browser's own image and canvas APIs: Chromium runs this when
 * e2e/portal.spec.ts shrinks a camera-sized photo (jsdom has neither).
 */
export const browserImages: Toolkit = {
  async decode(file) {
    if (typeof createImageBitmap === "function") {
      // phones store the rotation in EXIF; the bitmap is already upright
      const bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
      return { width: bitmap.width, height: bitmap.height, source: bitmap, close: () => bitmap.close() };
    }
    const url = URL.createObjectURL(file);
    const image = new Image();
    image.src = url;
    try {
      await image.decode();
    } catch (error) {
      URL.revokeObjectURL(url);
      throw error;
    }
    return {
      width: image.naturalWidth,
      height: image.naturalHeight,
      source: image,
      close: () => URL.revokeObjectURL(url),
    };
  },
  async encode(source, width, height, quality) {
    if (typeof OffscreenCanvas === "function") {
      const canvas = new OffscreenCanvas(width, height);
      paint(canvas.getContext("2d"), source, width, height);
      return canvas.convertToBlob({ type: "image/jpeg", quality });
    }
    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    paint(canvas.getContext("2d"), source, width, height);
    return new Promise((resolve, reject) =>
      canvas.toBlob(
        (blob) => (blob ? resolve(blob) : reject(new Error("JPEG encoding failed"))),
        "image/jpeg",
        quality,
      ),
    );
  },
};
