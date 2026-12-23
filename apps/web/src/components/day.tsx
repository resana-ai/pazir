import { formatDate, formatDateTime } from "@resana/ui/format";
import { useLocale } from "next-intl";

/** A date (Jalali in Persian, Gregorian in English) inside a <time> element. */
export function Day({ value, withTime = false }: { value?: string | null; withTime?: boolean }) {
  const locale = useLocale() as "fa" | "en";
  if (!value) return <span>—</span>;
  return <time dateTime={value}>{withTime ? formatDateTime(value, locale) : formatDate(value, locale)}</time>;
}

/** Whole days from today (Tehran) to an ISO date: positive in the future. */
export function daysUntil(iso: string, now: Date = new Date()): number {
  const tehran = new Date(now.toLocaleString("en-US", { timeZone: "Asia/Tehran" }));
  const today = Date.UTC(tehran.getFullYear(), tehran.getMonth(), tehran.getDate());
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  return Math.round((Date.UTC(y ?? 1970, (m ?? 1) - 1, d ?? 1) - today) / 86_400_000);
}
