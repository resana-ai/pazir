import { describe, expect, it } from "vitest";
import { csvCell, toCsv } from "./csv";

// Saving a file (`downloadText`) is checked by the downloads in e2e/import.spec.ts and reports.spec.ts.
describe("CSV files", () => {
  it("quotes separators and quotes, and neutralises formulas", () => {
    expect(csvCell("نیلوفر رضایی")).toBe("نیلوفر رضایی");
    expect(csvCell('say "hi", then go')).toBe('"say ""hi"", then go"');
    expect(csvCell("line\nbreak")).toBe('"line\nbreak"');
    expect(csvCell("=HYPERLINK(1)")).toBe("'=HYPERLINK(1)");
    expect(csvCell("+98912")).toBe("'+98912");
    expect(csvCell("@cmd")).toBe("'@cmd");
    expect(csvCell(-5)).toBe("-5");
    expect(csvCell(null)).toBe("");
    expect(csvCell(undefined)).toBe("");
  });

  it("writes a byte-order mark and CRLF line ends", () => {
    expect(
      toCsv([
        ["ردیف", "نام"],
        [3, "علی"],
      ]),
    ).toBe("﻿ردیف,نام\r\n3,علی\r\n");
  });
});
