import { describe, expect, it } from "vitest";
import { MAX_BYTES, missingChunks, rejectFile } from "./chunks";

describe("resumable uploads", () => {
  it("sends only the chunks the API does not have", () => {
    expect(missingChunks(4, [])).toEqual([0, 1, 2, 3]);
    expect(missingChunks(4, [0, 2])).toEqual([1, 3]);
    expect(missingChunks(2, [0, 1])).toEqual([]);
  });

  it("refuses large files and unsupported types before sending", () => {
    expect(rejectFile({ size: MAX_BYTES + 1, type: "application/pdf" })).toBe("size");
    expect(rejectFile({ size: 10, type: "text/plain" })).toBe("type");
    expect(rejectFile({ size: 10, type: "image/jpeg" })).toBeNull();
  });
});
