/** The previous Core's copilot briefing for a page: what may be shown of it, and the link that
 * hands a suggestion to the copilot. Pure, so a page and a test can both read it. */

export interface Suggestion {
  title: string;
  detail: string;
  goal: string;
}

export interface Briefing {
  headline: string;
  items: Suggestion[];
}

function text(value: unknown, limit: number): string {
  return typeof value === "string" ? value.trim().slice(0, limit) : "";
}

/** What the previous Core's briefing may show: complete suggestions only, each bounded. */
export function sanitize(data: unknown): Briefing | null {
  if (!data || typeof data !== "object") return null;
  const record = data as { headline?: unknown; items?: unknown };
  const items = (Array.isArray(record.items) ? record.items : [])
    .map((item) => {
      const value = (item ?? {}) as Record<string, unknown>;
      return { title: text(value.title, 120), detail: text(value.detail, 400), goal: text(value.goal, 600) };
    })
    .filter((item) => item.title && item.goal)
    .slice(0, 4);
  const headline = text(record.headline, 300);
  return headline || items.length ? { headline, items } : null;
}

export function askHref(copilot: string, product: string, lang: "fa" | "en", _goal: string): string {
  return `${copilot}?${new URLSearchParams({ from: product, lang })}`;
}
