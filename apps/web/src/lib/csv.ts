/**
 * CSV files the panel hands to people (the import's error file, report tables). Spreadsheets
 * run cells that start with = + - @ as formulas, so such text is prefixed with an apostrophe
 * (OWASP "CSV injection"); numbers are written as they are.
 */
const FORMULA = /^[=+\-@\t\r]/;

export function csvCell(value: unknown): string {
  if (value === null || value === undefined) return "";
  let text = String(value);
  if (typeof value === "string" && FORMULA.test(text)) text = `'${text}`;
  return /[",\r\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
}

/** Rows → CSV with a byte-order mark (Excel then reads Persian as UTF-8) and CRLF line ends. */
export function toCsv(rows: readonly (readonly unknown[])[]): string {
  return `﻿${rows.map((row) => row.map(csvCell).join(",")).join("\r\n")}\r\n`;
}

/** Saves text as a file in the browser (no round trip: the data is already on the page). */
export function downloadText(filename: string, text: string, type = "text/csv;charset=utf-8"): void {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.rel = "noopener";
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 0);
}
