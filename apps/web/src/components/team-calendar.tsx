import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { cn } from "@resana/ui/cn";
import { localizeDigits } from "@resana/ui/format";
import { isoToJalali, JALALI_MONTHS_EN, JALALI_MONTHS_FA, WEEKDAYS_EN, WEEKDAYS_FA } from "@resana/ui/jalali";
import {
  CalendarClock,
  ChevronLeft,
  ChevronRight,
  FileSignature,
  ListChecks,
  MessagesSquare,
  Sunrise,
  type LucideIcon,
  UserCheck,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import type { ComponentProps } from "react";
import { StatusBadge } from "@/components/status";
import { Link } from "@/i18n/navigation";
import {
  byDay,
  CALENDAR_KINDS,
  type CalendarEvent,
  type CalendarKind,
  eventHref,
  isDayOff,
  milestoneDays,
  type MonthView,
} from "@/lib/calendar";

export interface CalendarData {
  today: string;
  weekend: number[];
  holidays: { day: string; title: string; kind: string }[];
  events: CalendarEvent[];
}

type Href = ComponentProps<typeof Link>["href"];

/** How many chips a day shows in the grid before "n more". */
const VISIBLE = 3;

const LOOK: Record<CalendarKind, { icon: LucideIcon; dot: string; chip: string }> = {
  start: { icon: Sunrise, dot: "bg-product", chip: "bg-product-soft text-product-fg" },
  signing_deadline: { icon: FileSignature, dot: "bg-warning", chip: "bg-warning-soft text-warning-fg" },
  check_in: { icon: MessagesSquare, dot: "bg-info", chip: "bg-info-soft text-info-fg" },
  probation_due: { icon: UserCheck, dot: "bg-success", chip: "bg-success-soft text-success-fg" },
  tasks_due: { icon: ListChecks, dot: "bg-line-strong", chip: "bg-surface-2 text-fg" },
};
const LATE = { dot: "bg-danger", chip: "bg-danger-soft text-danger-fg" };

/** `/calendar?month=1405-08&kinds=start,check_in`; all kinds is the default and stays out of the URL. */
export function calendarHref(month: string, kinds: readonly CalendarKind[]): string {
  const query = new URLSearchParams({ month });
  if (kinds.length < CALENDAR_KINDS.length) query.set("kinds", kinds.join(","));
  return `/calendar?${query.toString()}`;
}

function useDates() {
  const locale = useLocale() as "fa" | "en";
  const tag = `${locale === "fa" ? "fa-IR" : "en-US"}-u-ca-persian`;
  const at = (iso: string) => new Date(`${iso}T00:00:00Z`);
  const weekday = new Intl.DateTimeFormat(tag, { weekday: "long", timeZone: "UTC" });
  const dayMonth = new Intl.DateTimeFormat(tag, { day: "numeric", month: "long", timeZone: "UTC" });
  const full = new Intl.DateTimeFormat(tag, { dateStyle: "full", timeZone: "UTC" });
  return {
    locale,
    weekday: (iso: string) => weekday.format(at(iso)),
    dayMonth: (iso: string) => dayMonth.format(at(iso)),
    full: (iso: string) => full.format(at(iso)),
    monthTitle: (view: MonthView) =>
      `${(locale === "fa" ? JALALI_MONTHS_FA : JALALI_MONTHS_EN)[view.jm - 1]} ${localizeDigits(view.jy, locale)}`,
  };
}

/** What an event says in a line: "First day", "Day-30 check-in opens", "3 tasks due". */
function useEventText() {
  const t = useTranslations("calendar");
  return (event: CalendarEvent): string => {
    if (event.kind === "tasks_due") return t("tasksDue", { count: event.count ?? 0 });
    if (event.kind === "check_in") {
      const days = milestoneDays(event.milestone);
      return event.status === "open" ? t("checkInCloses", { days }) : t("checkInOpens", { days });
    }
    return t(`kinds.${event.kind}`);
  };
}

/** The month's name, then the way to the previous and the next month and back to this one. */
export function MonthNav({
  view,
  kinds,
  thisMonth,
}: {
  view: MonthView;
  kinds: readonly CalendarKind[];
  thisMonth: string;
}) {
  const t = useTranslations("calendar");
  const { monthTitle, locale } = useDates();
  const Back = locale === "fa" ? ChevronRight : ChevronLeft;
  const Forward = locale === "fa" ? ChevronLeft : ChevronRight;
  return (
    <div className="flex shrink-0 items-center gap-3">
      <h2 className="tabular text-xl font-semibold" aria-live="polite">
        {monthTitle(view)}
      </h2>
      <div className="flex items-center gap-1">
        <Button asChild variant="outline" size="icon-sm">
          <Link href={calendarHref(view.previous, kinds) as Href} aria-label={t("previous")} rel="prev">
            <Back aria-hidden />
          </Link>
        </Button>
        <Button asChild variant="outline" size="icon-sm">
          <Link href={calendarHref(view.next, kinds) as Href} aria-label={t("next")} rel="next">
            <Forward aria-hidden />
          </Link>
        </Button>
        {view.key === thisMonth ? null : (
          <Button asChild variant="ghost" size="sm">
            <Link href={calendarHref(thisMonth, kinds) as Href}>
              <CalendarClock aria-hidden />
              {t("thisMonth")}
            </Link>
          </Button>
        )}
      </div>
    </div>
  );
}

/**
 * One switch per kind, each with how many of it the month holds. They are links, so a filtered
 * month can be shared and reloaded.
 */
export function KindFilter({
  month,
  kinds,
  available,
  counts = {},
}: {
  month: string;
  kinds: readonly CalendarKind[];
  /** The kinds this person may read at all. */
  available: readonly CalendarKind[];
  /** What the month holds of each kind, whatever the filter shows. */
  counts?: Partial<Record<CalendarKind, number>>;
}) {
  const t = useTranslations("calendar");
  const { locale } = useDates();
  const chosen = available.filter((kind) => kinds.includes(kind));
  const all = chosen.length === available.length;
  /** From "all", a kind shows only itself; after that each kind switches on and off. */
  const toggled = (kind: CalendarKind): CalendarKind[] => {
    if (all) return [kind];
    const next = chosen.includes(kind) ? chosen.filter((k) => k !== kind) : [...chosen, kind];
    const ordered = available.filter((k) => next.includes(k));
    return ordered.length === 0 || ordered.length === available.length ? [...CALENDAR_KINDS] : ordered;
  };
  const pill = "inline-flex h-8 items-center gap-1.5 rounded-full border px-3 text-sm font-medium transition-colors";
  const on = "border-transparent bg-fg text-bg";
  const off = "border-line bg-surface text-muted hover:border-line-strong hover:text-fg";
  return (
    <nav aria-label={t("filter")}>
      <ul className="flex flex-wrap items-center gap-2">
        <li>
          <Link
            href={calendarHref(month, CALENDAR_KINDS) as Href}
            aria-current={all ? "true" : undefined}
            className={cn(pill, all ? on : off)}
          >
            {t("all")}
          </Link>
        </li>
        {available.map((kind) => {
          const active = !all && chosen.includes(kind);
          const count = counts[kind] ?? 0;
          return (
            <li key={kind}>
              <Link
                href={calendarHref(month, toggled(kind)) as Href}
                aria-current={active ? "true" : undefined}
                className={cn(pill, active ? on : off)}
              >
                <span aria-hidden className={cn("size-2 rounded-full", LOOK[kind].dot)} />
                {t(`kinds.${kind}`)}
                {count > 0 ? (
                  <span className={cn("tabular text-xs", active ? "opacity-80" : "text-fg")}>
                    {localizeDigits(count, locale)}
                  </span>
                ) : null}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}

function Chip({ event }: { event: CalendarEvent }) {
  const text = useEventText();
  const look = LOOK[event.kind];
  const Icon = look.icon;
  const label = event.name_fa ? `${text(event)} — ${event.name_fa}` : text(event);
  // People stand out as coloured chips; a count of tasks is a quiet line under them.
  const tone = event.overdue
    ? LATE.chip
    : event.kind === "tasks_due"
      ? "text-muted hover:text-fg"
      : cn(look.chip, "hover:opacity-80");
  return (
    <Link
      href={eventHref(event) as Href}
      title={label}
      aria-label={label}
      className={cn(
        "flex min-w-0 items-center gap-1 rounded-md px-1.5 py-0.5 text-xs font-medium transition-[color,opacity]",
        tone,
      )}
    >
      <Icon aria-hidden className="size-3 shrink-0" />
      <span className="truncate">{event.name_fa ?? text(event)}</span>
    </Link>
  );
}

/**
 * The month as a table of weeks, Saturday first. From `md` up a day lists its events as chips; on a
 * phone it shows a dot per event and the list under the grid carries the detail.
 */
export function MonthGrid({ view, data }: { view: MonthView; data: CalendarData }) {
  const t = useTranslations("calendar");
  const { locale, full, monthTitle } = useDates();
  const days = byDay(data.events);
  const holidays = new Map(data.holidays.map((holiday) => [holiday.day, holiday.title]));
  const off = new Set(holidays.keys());
  const short = locale === "fa" ? WEEKDAYS_FA : WEEKDAYS_EN;
  return (
    <div className="overflow-hidden rounded-card border border-line bg-surface">
      <table className="w-full table-fixed border-collapse" aria-label={t("monthOf", { month: monthTitle(view) })}>
        <thead>
          <tr>
            {short.map((name, column) => (
              <th
                key={name}
                scope="col"
                abbr={t(`weekdays.${column}`)}
                className={cn(
                  "border-b border-line px-2 py-2 text-start text-xs font-medium text-muted",
                  data.weekend.includes((column + 5) % 7) && "text-danger-fg",
                )}
              >
                <span className="md:hidden">{name}</span>
                <span className="hidden md:inline">{t(`weekdays.${column}`)}</span>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {view.weeks.map((week) => (
            <tr key={week[0]}>
              {week.map((iso, column) => {
                const events = days.get(iso) ?? [];
                const outside = iso < view.first || iso > view.last;
                const dayOff = isDayOff(iso, column, data.weekend, off);
                const today = iso === data.today;
                const holiday = holidays.get(iso);
                return (
                  <td
                    key={iso}
                    data-day={iso}
                    aria-current={today ? "date" : undefined}
                    className={cn(
                      "h-16 border-b border-e border-line p-1.5 align-top last:border-e-0 md:h-28",
                      "[tr:last-child>&]:border-b-0",
                      dayOff ? "bg-sunken" : outside && "bg-bg",
                    )}
                  >
                    <div className="flex items-center justify-between gap-1">
                      <span
                        className={cn(
                          "tabular grid size-6 place-items-center rounded-full text-xs",
                          today
                            ? "bg-product-strong font-semibold text-white"
                            : dayOff
                              ? "text-danger-fg"
                              : outside && "text-muted",
                        )}
                      >
                        <span aria-hidden>{localizeDigits(isoToJalali(iso).jd, locale)}</span>
                        <span className="sr-only">{full(iso)}</span>
                      </span>
                      {holiday ? (
                        <span
                          className="hidden min-w-0 truncate text-[0.6875rem] text-danger-fg md:block"
                          title={holiday}
                        >
                          {holiday}
                        </span>
                      ) : null}
                    </div>
                    {events.length > 0 ? (
                      <>
                        <ul className="mt-1 hidden flex-col gap-1 md:flex">
                          {events.slice(0, VISIBLE).map((event, index) => (
                            <li
                              key={`${event.kind}-${event.ref_id ?? event.new_hire_id ?? index}-${event.milestone ?? ""}`}
                            >
                              <Chip event={event} />
                            </li>
                          ))}
                          {events.length > VISIBLE ? (
                            <li>
                              <a href={`#day-${iso}`} className="px-1.5 text-xs text-muted hover:text-fg">
                                {t("more", { count: events.length - VISIBLE })}
                              </a>
                            </li>
                          ) : null}
                        </ul>
                        <a
                          href={`#day-${iso}`}
                          aria-label={t("eventsOn", { count: events.length, date: full(iso) })}
                          className="mt-1.5 flex flex-wrap gap-1 md:hidden"
                        >
                          {events.slice(0, 4).map((event, index) => (
                            <span
                              key={index}
                              aria-hidden
                              className={cn("size-1.5 rounded-full", event.overdue ? LATE.dot : LOOK[event.kind].dot)}
                            />
                          ))}
                        </a>
                      </>
                    ) : null}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** The next seven days in one row, as the dashboard shows them; the calendar has the whole month. */
export function WeekAhead({ days, data }: { days: readonly string[]; data: CalendarData }) {
  const t = useTranslations("calendar");
  const { locale, weekday, full } = useDates();
  const events = byDay(data.events);
  const holidays = new Map(data.holidays.map((holiday) => [holiday.day, holiday.title]));
  return (
    <ol className="grid auto-cols-[minmax(7.5rem,1fr)] grid-flow-col gap-2 overflow-x-auto pb-1">
      {days.map((iso) => {
        const list = events.get(iso) ?? [];
        const today = iso === data.today;
        const holiday = holidays.get(iso);
        return (
          <li
            key={iso}
            data-day={iso}
            aria-current={today ? "date" : undefined}
            className={cn(
              "flex min-h-28 min-w-0 flex-col gap-1.5 rounded-control border p-2",
              today ? "border-product bg-product-soft/40" : "border-line",
            )}
          >
            <p className="flex items-baseline justify-between gap-2 text-xs">
              <span
                className={cn("font-medium", today ? "text-product-fg" : holiday ? "text-danger-fg" : "text-muted")}
              >
                {today ? t("today") : weekday(iso)}
              </span>
              <span className="tabular text-muted">
                <span aria-hidden>{localizeDigits(isoToJalali(iso).jd, locale)}</span>
                <span className="sr-only">{full(iso)}</span>
              </span>
            </p>
            {holiday ? <p className="truncate text-[0.6875rem] text-danger-fg">{holiday}</p> : null}
            {list.length > 0 ? (
              <ul className="flex flex-col gap-1">
                {list.slice(0, VISIBLE).map((event, index) => (
                  <li key={`${event.kind}-${event.ref_id ?? event.new_hire_id ?? index}-${event.milestone ?? ""}`}>
                    <Chip event={event} />
                  </li>
                ))}
                {list.length > VISIBLE ? (
                  <li>
                    <Link href={`/calendar#day-${iso}` as Href} className="px-1.5 text-xs text-muted hover:text-fg">
                      {t("more", { count: list.length - VISIBLE })}
                    </Link>
                  </li>
                ) : null}
              </ul>
            ) : holiday ? null : (
              <p aria-hidden className="px-1.5 text-xs text-muted">
                —
              </p>
            )}
          </li>
        );
      })}
    </ol>
  );
}

function EventStatus({ event }: { event: CalendarEvent }) {
  const t = useTranslations("calendar");
  if (event.kind === "start") {
    return event.readiness ? (
      <StatusBadge kind="readiness" value={event.readiness} />
    ) : event.status ? (
      <StatusBadge kind="newHire" value={event.status} />
    ) : null;
  }
  if (event.kind === "signing_deadline" && event.status) return <StatusBadge kind="contract" value={event.status} />;
  if (event.kind === "probation_due" && event.status) return <StatusBadge kind="probation" value={event.status} />;
  if (event.kind === "check_in") {
    return event.status === "open" ? (
      <Badge tone="warning" dot>
        {t("formsWaiting", { count: event.count ?? 0 })}
      </Badge>
    ) : (
      <Badge tone="neutral" dot>
        {t("planned")}
      </Badge>
    );
  }
  return null;
}

/** The same month as a list: only the days that have something, each with its events in full. */
export function Agenda({ view, data }: { view: MonthView; data: CalendarData }) {
  const t = useTranslations("calendar");
  const text = useEventText();
  const { weekday, dayMonth } = useDates();
  const holidays = new Map(data.holidays.map((holiday) => [holiday.day, holiday.title]));
  const days = [...byDay(data.events.filter((event) => event.day >= view.first && event.day <= view.last))];
  if (days.length === 0) return <p className="py-6 text-sm text-muted">{t("empty")}</p>;
  return (
    <ol className="divide-y divide-line">
      {days.map(([iso, events]) => (
        <li key={iso} id={`day-${iso}`} className="grid scroll-mt-24 gap-3 py-4 sm:grid-cols-[10rem_1fr]">
          <div className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5 sm:flex-col">
            <time dateTime={iso} className="tabular font-semibold">
              {dayMonth(iso)}
            </time>
            <span className="text-xs text-muted">
              {weekday(iso)}
              {iso === data.today ? ` · ${t("today")}` : ""}
            </span>
            {holidays.has(iso) ? <span className="text-xs text-danger-fg">{holidays.get(iso)}</span> : null}
          </div>
          <ul className="flex min-w-0 flex-col gap-3">
            {events.map((event, index) => {
              const look = LOOK[event.kind];
              const Icon = look.icon;
              return (
                <li
                  key={`${event.kind}-${event.ref_id ?? event.new_hire_id ?? index}-${event.milestone ?? ""}`}
                  className="flex items-start gap-3 sm:items-center"
                >
                  <span
                    aria-hidden
                    className={cn(
                      "grid size-8 shrink-0 place-items-center rounded-control",
                      event.overdue ? LATE.chip : look.chip,
                    )}
                  >
                    <Icon className="size-4" />
                  </span>
                  {/* On a phone the badges go under the text, so a name never gives way to them. */}
                  <div className="min-w-0 flex-1 sm:flex sm:items-center sm:gap-3">
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-medium">
                        <Link href={eventHref(event) as Href} className="hover:underline">
                          {event.name_fa ?? text(event)}
                        </Link>
                        {event.position_title ? (
                          <span className="font-normal text-muted"> · {event.position_title}</span>
                        ) : null}
                      </p>
                      {event.name_fa ? <p className="text-xs text-muted">{text(event)}</p> : null}
                    </div>
                    <div className="mt-1.5 flex flex-wrap items-center gap-1.5 empty:hidden sm:mt-0 sm:justify-end">
                      {event.overdue ? <Badge tone="danger">{t("overdue")}</Badge> : null}
                      <EventStatus event={event} />
                    </div>
                  </div>
                </li>
              );
            })}
          </ul>
        </li>
      ))}
    </ol>
  );
}
