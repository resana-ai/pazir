import { toLatinDigits } from "@resana/ui/format";

export type PayPeriod = "month" | "hour" | "day" | "project" | "none";
type Locale = "fa" | "en";

export const PAY_LIMITS: Record<Exclude<PayPeriod, "none">, readonly [number, number]> = {
  month: [2_000_000, 200_000_000],
  hour: [20_000, 10_000_000],
  day: [150_000, 50_000_000],
  project: [500_000, 20_000_000_000],
};

const PERIODS: Record<PayPeriod, Record<Locale, string>> = {
  month: { fa: "در ماه", en: "a month" },
  hour: { fa: "در ساعت", en: "an hour" },
  day: { fa: "در روز", en: "a day" },
  project: { fa: "برای پروژه", en: "for the project" },
  none: { fa: "", en: "" },
};

const SCALES = [
  { size: 1_000_000_000, step: 10_000_000, fa: "میلیارد", en: "billion" },
  { size: 1_000_000, step: 10_000, fa: "میلیون", en: "million" },
  { size: 1_000, step: 1_000, fa: "هزار", en: "thousand" },
];

export function wageRials(text: string): number | null {
  const value = toLatinDigits(text.trim())
    .replaceAll("٬", ",")
    .replaceAll("٫", ".")
    .replace(/[\u00a0\u202f]/g, " ");
  if (!/^(?:\d+|\d{1,3}(?:,\d{3})+|\d{1,3}(?: \d{3})+)(?:\.\d)?$/.test(value)) return null;
  const [whole, tenth = "0"] = value.replace(/[, ]/g, "").split(".");
  const amount = Number(whole) * 10 + Number(tenth);
  return Number.isSafeInteger(amount) ? amount : null;
}

function parts(amount: number, locale: Locale) {
  const scale = SCALES.find((s) => amount >= s.size && amount % s.step === 0);
  const number = new Intl.NumberFormat(locale === "fa" ? "fa-IR" : "en-US", { maximumFractionDigits: 2 }).format(
    scale ? amount / scale.size : amount,
  );
  return { number, scale: scale ? scale[locale] : "" };
}

export function tomanWords(low: number, high: number, locale: Locale, period: PayPeriod = "month"): string {
  if (!low && !high) return "";
  const fa = locale === "fa";
  const tail = [fa ? "تومان" : "toman", PERIODS[period][locale]];
  const from = parts(low, locale);
  const to = parts(high, locale);
  const words =
    low && high && low !== high
      ? [from.number, from.scale === to.scale ? "" : from.scale, fa ? "تا" : "to", to.number, to.scale]
      : low && high
        ? [from.number, from.scale]
        : low
          ? [fa ? "از" : "from", from.number, from.scale]
          : [fa ? "تا" : "up to", to.number, to.scale];
  return [...words, ...tail].filter(Boolean).join(" ");
}

export function payProblem(
  low: number,
  high: number,
  period: Exclude<PayPeriod, "none"> = "month",
): "order" | "low" | "high" | null {
  if (low && high && low > high) return "order";
  const [least, most] = PAY_LIMITS[period];
  const given = [low, high].filter(Boolean);
  if (given.some((v) => v < least)) return "low";
  return given.some((v) => v > most) ? "high" : null;
}
