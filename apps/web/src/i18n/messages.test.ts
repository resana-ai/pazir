import { describe, expect, it } from "vitest";
import en from "./messages/en.json";
import fa from "./messages/fa.json";

/** Every key path of a message tree, e.g. "settings.tabs.employer". */
function keys(tree: Record<string, unknown>, prefix = ""): string[] {
  return Object.entries(tree).flatMap(([key, value]) =>
    value && typeof value === "object"
      ? keys(value as Record<string, unknown>, `${prefix}${key}.`)
      : [`${prefix}${key}`],
  );
}

describe("messages", () => {
  it("has the same keys in Persian and English", () => {
    expect(keys(en).sort()).toEqual(keys(fa).sort());
  });

  // `{name}` and `{name, plural, …}`; the text of a plural branch (`one {# day}`) is not one
  const placeholders = (text: unknown) =>
    [...String(text).matchAll(/([^\s{}]*)\s*\{(\w+)(?:,|\})/g)]
      .filter((match) => !/^(=\d+|zero|one|two|few|many|other)$/.test(match[1] ?? ""))
      .map((match) => match[2])
      .sort();

  it("checks both endpoints of a compact interval and ignores ICU selectors", () => {
    expect(placeholders("{start}–{end} of {count}")).toEqual(["count", "end", "start"]);
    expect(placeholders("{total, plural, one {day} other {days}}")).toEqual(["total"]);
  });

  it("uses the same placeholders in both languages", () => {
    const lookup = (tree: Record<string, unknown>, path: string) =>
      path.split(".").reduce<unknown>((node, part) => (node as Record<string, unknown>)[part], tree);
    for (const path of keys(en)) {
      expect([path, placeholders(lookup(fa, path))]).toEqual([path, placeholders(lookup(en, path))]);
    }
  });
});
