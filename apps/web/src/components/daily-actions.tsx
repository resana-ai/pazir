"use client";

import { DatePicker } from "@resana/ui/date-picker";
import {
  ArrowLeft,
  ChevronLeft,
  ChevronRight,
  Download,
  ListChecks,
  RotateCcw,
  Search,
  SlidersHorizontal,
  X,
} from "lucide-react";
import { useLocale } from "next-intl";
import { type KeyboardEvent, useId, useRef, useState } from "react";

import { routing } from "@/i18n/routing";

export type ActionItem = {
  href: string;
  title: string;
  detail: string;
  date?: string | null;
  searchTerms?: string[];
  criteria?: Record<string, string[]>;
};

export type ActionGroup = {
  code: string;
  label: string;
  action: string;
  items: ActionItem[];
  placeholder?: string;
  dateLabel?: string;
  partial?: boolean;
  unavailable?: boolean;
};

const PAGE_SIZE = 4;

type Filters = { text: string; from: string; to: string; order: string; choices: Record<string, string> };

const blank: Filters = { text: "", from: "", to: "", order: "", choices: {} };
const tehran = new Intl.DateTimeFormat("sv-SE", {
  timeZone: "Asia/Tehran",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
});

function day(item: ActionItem) {
  if (!item.date) return "";
  const date = new Date(item.date);
  return Number.isFinite(date.getTime()) ? tehran.format(date) : "";
}

function normalize(text: string) {
  return text
    .normalize("NFKC")
    .toLowerCase()
    .replace(/ي/g, "ی")
    .replace(/ك/g, "ک")
    .replace(/[۰-۹٠-٩]/g, (c) => String(c.charCodeAt(0) % 16))
    .replace(/[\u064b-\u0652\s\u200c]+/g, " ")
    .trim();
}

function filterItems(items: ActionItem[], filters: Filters, locale: string) {
  const query = normalize(filters.text).split(" ");
  const chosen = Object.entries(filters.choices).filter(([, value]) => value);
  const matches = items.filter((item) => {
    if (filters.from || filters.to) {
      const value = day(item);
      if (!value || value < filters.from || (filters.to && value > filters.to)) return false;
    }
    if (chosen.some(([label, value]) => !item.criteria?.[label]?.includes(value))) return false;
    const text = normalize(
      [item.title, item.detail, ...(item.searchTerms ?? []), ...Object.values(item.criteria ?? {}).flat()].join(" "),
    );
    return query.every((term) => text.includes(term));
  });
  if (filters.order === "title") matches.sort((a, b) => a.title.localeCompare(b.title, locale));
  if (filters.order === "early" || filters.order === "late") {
    const sign = filters.order === "early" ? 1 : -1;
    matches.sort((a, b) => {
      const x = day(a);
      const y = day(b);
      return x && y ? sign * x.localeCompare(y) : Number(!x) - Number(!y);
    });
  }
  return matches;
}

function choicesFor(items: ActionItem[]) {
  const result = new Map<string, Set<string>>();
  for (const item of items) {
    for (const [label, values] of Object.entries(item.criteria ?? {})) {
      for (const value of values) {
        if (!value) continue;
        if (!result.has(label)) result.set(label, new Set<string>());
        result.get(label)?.add(value);
      }
    }
  }
  return result;
}

// Only machine-defined categories and counts leave the browser. No individual record fields.
export function actionCsv(groups: ActionGroup[]) {
  return (
    [
      "category,loaded_count,coverage",
      ...groups.map(({ code, items, partial, unavailable }) => {
        const category = /^[a-z][a-z0-9_]*$/.test(code) ? code : "other";
        if (unavailable) return category + ",,unavailable";
        return [category, items.length, partial ? "partial" : "complete"].join(",");
      }),
    ].join("\r\n") + "\r\n"
  );
}

export function DailyActions({ heading, groups }: { heading: string; groups: ActionGroup[] }) {
  const locale = useLocale();
  const fa = locale === "fa";
  const prefix = locale === routing.defaultLocale ? "" : "/" + locale;
  const [choice, setChoice] = useState<string>();
  const [page, setPage] = useState(0);
  const [filters, setFilters] = useState(blank);
  const [expanded, setExpanded] = useState(false);
  const filterId = useId();
  const trigger = useRef<HTMLButtonElement>(null);
  function dismiss(event: KeyboardEvent<HTMLElement>) {
    if (!expanded || event.key !== "Escape" || event.defaultPrevented) return;
    if (!(event.target instanceof Node) || !event.currentTarget.contains(event.target)) return;
    event.preventDefault();
    event.stopPropagation();
    setExpanded(false);
    trigger.current?.focus();
  }
  function clearFilter(remove: () => void) {
    remove();
    trigger.current?.focus();
  }
  function update(changes: Partial<Filters>) {
    setPage(0);
    setFilters((before) => ({ ...before, ...changes }));
  }
  const group =
    groups.find((item) => item.code === choice) ?? groups.find((item) => item.items.length > 0) ?? groups[0];
  if (!group) return null;
  const number = new Intl.NumberFormat(fa ? "fa-IR" : "en");
  const date = new Intl.DateTimeFormat(fa ? "fa-IR" : "en-GB", {
    timeZone: "Asia/Tehran",
    day: "numeric",
    month: "short",
  });
  const dated = group.items.some((item) => item.date);
  const criteria = choicesFor(group.items);
  const sorted = filterItems(group.items, filters, locale);
  const reversed = Boolean(filters.from && filters.to && filters.from > filters.to);
  const orderNames: Record<string, string> = {
    title: fa ? "ترتیب الفبا" : "Alphabetical",
    early: fa ? "زودترین تاریخ" : "Earliest first",
    late: fa ? "دیرترین تاریخ" : "Latest first",
  };
  const chipList: [string, () => void][] = [];
  if (filters.text.trim()) chipList.push([filters.text.trim(), () => update({ text: "" })]);
  if (filters.from) chipList.push([(fa ? "از " : "From ") + filters.from, () => update({ from: "" })]);
  if (filters.to) chipList.push([(fa ? "تا " : "Through ") + filters.to, () => update({ to: "" })]);
  if (filters.order) chipList.push([orderNames[filters.order] ?? filters.order, () => update({ order: "" })]);
  for (const [label, value] of Object.entries(filters.choices)) {
    if (value) chipList.push([label + " · " + value, () => update({ choices: { ...filters.choices, [label]: "" } })]);
  }
  const anyFilter = chipList.length > 0;
  const pages = Math.max(1, Math.ceil(sorted.length / PAGE_SIZE));
  const current = Math.min(page, pages - 1);
  const start = current * PAGE_SIZE;
  const exportCounts = () => {
    const csv = new Blob([actionCsv(groups)], { type: "text/csv;charset=utf-8" });
    const link = document.createElement("a");
    link.href = URL.createObjectURL(csv);
    link.download = "pazira-action-counts.csv";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  };
  return (
    <section aria-label={heading} className="daily-actions">
      <header>
        <h2>
          <ListChecks size={19} aria-hidden /> {heading}
        </h2>
        <button
          type="button"
          onClick={exportCounts}
          title={
            fa ? "تعدادهای پیش از فیلتر، بدون اطلاعات شخصی" : "All loaded lists before filtering, no personal details"
          }
        >
          <Download size={16} aria-hidden /> {fa ? "خلاصهٔ CSV" : "Export counts"}
        </button>
      </header>
      <div className="daily-picks" role="group" aria-label={heading}>
        {groups.map((item) => (
          <button
            type="button"
            key={item.code}
            aria-pressed={item.code === group.code}
            data-queue={item.code}
            onClick={() => {
              setChoice(item.code);
              update(blank);
            }}
          >
            {item.label}
            <b dir="ltr">{item.unavailable ? "—" : number.format(item.items.length)}</b>
          </button>
        ))}
      </div>
      {!group.unavailable && (group.items.length > 0 || anyFilter) && (
        <div className="daily-filter" role="search" aria-label={heading}>
          <div className="daily-filter-bar">
            <label className="daily-search">
              <Search size={16} aria-hidden />
              <input
                type="search"
                maxLength={100}
                autoComplete="off"
                dir="auto"
                value={filters.text}
                aria-label={fa ? "جست‌وجو در فهرست" : "Search this list"}
                placeholder={group.placeholder || (fa ? "جست‌وجو در فهرست" : "Search this list")}
                onChange={(event) => update({ text: event.target.value })}
              />
            </label>
            <button
              type="button"
              ref={trigger}
              aria-expanded={expanded}
              aria-controls={filterId}
              onKeyDown={dismiss}
              onClick={() => setExpanded(!expanded)}
            >
              <SlidersHorizontal size={16} aria-hidden />
              {fa ? "فیلترهای پیشرفته" : "Advanced filters"}
              {anyFilter && <b>{number.format(chipList.length)}</b>}
            </button>
            <span role="status" aria-atomic="true">
              {number.format(sorted.length)} {fa ? "از" : "of"} {number.format(group.items.length)}{" "}
              {fa ? "مورد" : "loaded"}
            </span>
          </div>
          <div className="daily-criteria" id={filterId} hidden={!expanded} onKeyDown={dismiss}>
            {Array.from(criteria, ([name, values]) => (
              <label key={name}>
                {name}
                <select
                  value={filters.choices[name] || ""}
                  onChange={(event) => update({ choices: { ...filters.choices, [name]: event.target.value } })}
                >
                  <option value="">{fa ? "همه" : "All"}</option>
                  {Array.from(values)
                    .sort((a, b) => a.localeCompare(b, locale))
                    .map((value) => (
                      <option key={value} value={value}>
                        {value}
                      </option>
                    ))}
                </select>
              </label>
            ))}
            {dated &&
              (["from", "to"] as const).map((key) => (
                <label key={key}>
                  {group.dateLabel || (fa ? "تاریخ" : "Date")} ·{" "}
                  {key === "from" ? (fa ? "از" : "From") : fa ? "تا" : "Through"}
                  <DatePicker
                    value={filters[key] || null}
                    aria-invalid={reversed}
                    onChange={(value) => update({ [key]: value ?? "" })}
                  />
                </label>
              ))}
            <label>
              {fa ? "مرتب‌سازی" : "Sort by"}
              <select value={filters.order} onChange={(event) => update({ order: event.target.value })}>
                <option value="">{fa ? "پیش‌فرض" : "Default order"}</option>
                {Object.entries(orderNames)
                  .filter(([value]) => dated || value === "title")
                  .map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
              </select>
            </label>
          </div>
          {anyFilter && (
            <div className="daily-chips">
              {chipList.map(([value, clear], index) => (
                <button
                  type="button"
                  key={index}
                  onClick={() => clearFilter(clear)}
                  aria-label={(fa ? "حذف " : "Remove ") + value}
                >
                  <bdi>{value}</bdi>
                  <X size={14} aria-hidden />
                </button>
              ))}
              <button type="button" className="daily-reset" onClick={() => clearFilter(() => update(blank))}>
                <RotateCcw size={14} aria-hidden />
                {fa ? "حذف همهٔ فیلترها" : "Reset filters"}
              </button>
            </div>
          )}
        </div>
      )}
      <div aria-live="polite">
        {group.unavailable ? (
          <p>
            {fa ? "دریافت این فهرست ممکن نشد. دوباره صفحه را باز کنید." : "Could not load this list. Refresh to retry."}
          </p>
        ) : reversed ? (
          <p>
            {fa ? "تاریخ پایان نباید پیش از تاریخ آغاز باشد." : "The end date cannot be earlier than the start date."}
          </p>
        ) : anyFilter && sorted.length === 0 ? (
          <p>
            {fa
              ? "موردی پیدا نشد. یکی از فیلترها را حذف کنید یا همه را پاک کنید."
              : "No matches. Remove a filter or reset the list."}
          </p>
        ) : group.items.length === 0 ? (
          <p>{fa ? "در این فهرست کاری برای پیگیری نیست." : "Nothing to follow up in this list."}</p>
        ) : (
          sorted.slice(start, start + PAGE_SIZE).map((item, index) => (
            <a key={item.href + ":" + index} className="daily-item" href={prefix + item.href}>
              <span>
                <strong>{item.title}</strong>
                <small>{item.detail}</small>
              </span>
              {item.date && day(item) && <time dateTime={item.date}>{date.format(new Date(item.date))}</time>}
              <span>
                {group.action}
                <ArrowLeft size={15} aria-hidden className="ltr:rotate-180" />
              </span>
            </a>
          ))
        )}
        {!group.unavailable && group.partial && (
          <p>
            {fa
              ? "فهرست کامل نیست. تعدادها فقط موارد دریافت‌شده را نشان می‌دهند."
              : "More records exist. Counts cover the loaded results only."}
          </p>
        )}
      </div>
      {pages > 1 && (
        <footer>
          <button type="button" disabled={!current} onClick={() => setPage(current - 1)}>
            <ChevronLeft size={16} className="rtl:rotate-180" aria-hidden />
            {fa ? "قبلی" : "Previous"}
          </button>
          <span>
            {number.format(current + 1)} / {number.format(pages)}
          </span>
          <button type="button" disabled={current + 1 === pages} onClick={() => setPage(current + 1)}>
            {fa ? "بعدی" : "Next"}
            <ChevronRight size={16} className="rtl:rotate-180" aria-hidden />
          </button>
        </footer>
      )}
    </section>
  );
}
