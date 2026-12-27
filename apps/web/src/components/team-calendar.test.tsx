import { render, screen, within } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { describe, expect, it, vi } from "vitest";
import en from "@/i18n/messages/en.json";
import { type CalendarEvent, monthCounts, monthView } from "@/lib/calendar";
import { messages, renderFa } from "@/test-utils";
import { Agenda, type CalendarData, calendarHref, KindFilter, MonthGrid, MonthNav, WeekAhead } from "./team-calendar";

vi.mock("@/i18n/navigation", () => ({
  Link: ({ href, children, ...props }: { href: string; children: React.ReactNode }) => (
    <a href={href} {...props}>
      {children}
    </a>
  ),
}));

const c = messages.calendar;
const view = monthView({ jy: 1405, jm: 8 });
const person = { new_hire_id: "nh_1", name_fa: "نیلوفر رضایی", position_title: "حسابدار ارشد" };
const events: CalendarEvent[] = [
  { kind: "signing_deadline", day: "2026-11-10", ...person, status: "sent", ref_id: "ctr_1", overdue: true },
  { kind: "start", day: "2026-11-14", ...person, status: "preboarding", readiness: "at_risk", ref_id: "nh_1" },
  {
    kind: "start",
    day: "2026-11-14",
    new_hire_id: "nh_2",
    name_fa: "کاوه مرادی",
    status: "onboarding",
    ref_id: "nh_2",
  },
  { kind: "check_in", day: "2026-11-14", ...person, status: "planned", milestone: "d30" },
  { kind: "check_in", day: "2026-11-14", ...person, status: "open", milestone: "d60", count: 2 },
  { kind: "tasks_due", day: "2026-11-14", count: 3 },
  { kind: "probation_due", day: "2026-11-18", ...person, status: "scheduled", ref_id: "prb_1" },
  { kind: "tasks_due", day: "2026-11-24", count: 4 },
];
const data: CalendarData = {
  today: "2026-11-12",
  weekend: [4],
  holidays: [{ day: "2026-11-16", title: "تعطیلی شرکت", kind: "org" }],
  events,
};

const inEnglish = (ui: React.ReactNode) =>
  render(
    <NextIntlClientProvider locale="en" messages={en} timeZone="Asia/Tehran">
      {ui}
    </NextIntlClientProvider>,
  );

describe("team calendar", () => {
  it("draws the month as weeks from Saturday, with today, days off and each day's events", () => {
    renderFa(<MonthGrid view={view} data={data} />);
    const table = screen.getByRole("table", { name: "تقویم آبان ۱۴۰۵" });
    const headers = within(table).getAllByRole("columnheader");
    expect(headers.map((header) => header.getAttribute("abbr"))).toEqual(Object.values(c.weekdays));
    expect(headers[6]).toHaveClass("text-danger-fg");
    expect(within(table).getAllByRole("row")).toHaveLength(7);

    const today = table.querySelector('[data-day="2026-11-12"]') as HTMLElement;
    expect(today).toHaveAttribute("aria-current", "date");
    expect(today).toHaveTextContent("۲۱");
    expect(table.querySelector('[data-day="2026-11-13"]')).toHaveClass("bg-sunken"); // Friday
    const holiday = table.querySelector('[data-day="2026-11-16"]') as HTMLElement;
    expect(holiday).toHaveClass("bg-sunken");
    expect(holiday).toHaveTextContent("تعطیلی شرکت");
    // the days of the neighbouring months sit on the page's own background, at full contrast
    expect(table.querySelector('[data-day="2026-10-17"]')).toHaveClass("bg-bg");
    expect(table.querySelector('[data-day="2026-11-24"]')).toHaveClass("bg-bg");
    expect(table.querySelector('[data-day="2026-11-14"]')).not.toHaveClass("bg-bg");

    const busy = within(table.querySelector('[data-day="2026-11-14"]') as HTMLElement);
    const chips = busy.getAllByRole("link");
    expect(chips.slice(0, 3).map((chip) => chip.getAttribute("aria-label"))).toEqual([
      `${c.kinds.start} — نیلوفر رضایی`,
      `${c.kinds.start} — کاوه مرادی`,
      "پیگیری روز ۳۰ باز می‌شود — نیلوفر رضایی",
    ]);
    expect(chips[0]).toHaveAttribute("href", "/new-hires/nh_1");
    expect(busy.getByRole("link", { name: "۲ مورد دیگر" })).toHaveAttribute("href", "#day-2026-11-14");
    expect(busy.getByRole("link", { name: /^۵ مورد در / })).toHaveAttribute("href", "#day-2026-11-14");

    const late = within(table.querySelector('[data-day="2026-11-10"]') as HTMLElement).getAllByRole("link")[0];
    expect(late).toHaveClass("bg-danger-soft");
    expect(late).toHaveAttribute("href", "/new-hires/nh_1/contract");
  });

  it("lists the month day by day with what each event is and where it stands", () => {
    renderFa(<Agenda view={view} data={data} />);
    const days = screen.getAllByRole("listitem").filter((item) => item.id.startsWith("day-"));
    expect(days.map((day) => day.id)).toEqual(["day-2026-11-10", "day-2026-11-14", "day-2026-11-18"]);

    const deadline = within(days[0] as HTMLElement);
    expect(deadline.getByText(c.kinds.signing_deadline)).toBeInTheDocument();
    expect(deadline.getByText(c.overdue)).toBeInTheDocument();
    expect(deadline.getByText(messages.status.contract.sent)).toBeInTheDocument();
    expect(deadline.getByRole("link", { name: "نیلوفر رضایی" })).toHaveAttribute("href", "/new-hires/nh_1/contract");

    const busy = within(days[1] as HTMLElement);
    expect(busy.getByText("۲۳ آبان")).toBeInTheDocument();
    expect(busy.getByText("شنبه")).toBeInTheDocument();
    expect(busy.getByText(messages.status.readiness.at_risk)).toBeInTheDocument();
    expect(busy.getByText(messages.status.newHire.onboarding)).toBeInTheDocument();
    expect(busy.getByText("پیگیری روز ۳۰ باز می‌شود")).toBeInTheDocument();
    expect(busy.getByText(c.planned)).toBeInTheDocument();
    expect(busy.getByText("مهلت پاسخ به پیگیری روز ۶۰")).toBeInTheDocument();
    expect(busy.getByText("۲ فرم منتظر پاسخ")).toBeInTheDocument();
    expect(busy.getByRole("link", { name: "مهلت ۳ کار" })).toHaveAttribute("href", "/tasks");
    expect(busy.getAllByText(/حسابدار ارشد/)).toHaveLength(3);

    const probation = within(days[2] as HTMLElement);
    expect(probation.getByRole("link", { name: "نیلوفر رضایی" })).toHaveAttribute("href", "/probation/prb_1");
    expect(probation.getByText(messages.status.probation.scheduled)).toBeInTheDocument();
  });

  it("marks today in the list and says so when a month is empty", () => {
    const { unmount } = renderFa(
      <Agenda view={view} data={{ ...data, events: [{ kind: "tasks_due", day: "2026-11-12", count: 1 }] }} />,
    );
    expect(screen.getByText(`پنجشنبه · ${c.today}`)).toBeInTheDocument();
    expect(screen.queryByText("تعطیلی شرکت")).toBeNull();
    expect(screen.getByRole("link", { name: "مهلت ۱ کار" })).toBeInTheDocument();
    unmount();
    const off = renderFa(
      <Agenda view={view} data={{ ...data, events: [{ kind: "tasks_due", day: "2026-11-16", count: 2 }] }} />,
    );
    expect(screen.getByText("تعطیلی شرکت")).toHaveClass("text-danger-fg");
    off.unmount();
    renderFa(<Agenda view={view} data={{ ...data, events: [] }} />);
    expect(screen.getByText(c.empty)).toBeInTheDocument();
  });

  it("shows on each filter pill what the month holds, leaving out the neighbouring months", () => {
    const all = ["start", "signing_deadline", "check_in", "probation_due", "tasks_due"] as const;
    renderFa(<KindFilter month="1405-08" kinds={all} available={all} counts={monthCounts(events, view)} />);
    const nav = within(screen.getByRole("navigation", { name: c.filter }));
    expect(nav.getAllByRole("link").map((link) => link.textContent)).toEqual([
      c.all,
      `${c.kinds.start}۲`,
      `${c.kinds.signing_deadline}۱`,
      `${c.kinds.check_in}۲`,
      `${c.kinds.probation_due}۱`,
      `${c.kinds.tasks_due}۳`,
    ]);
  });

  it("moves between months and back to this one, keeping the filter", () => {
    const { unmount } = renderFa(<MonthNav view={view} kinds={["start"]} thisMonth="1405-08" />);
    expect(screen.getByRole("heading", { name: "آبان ۱۴۰۵" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: c.previous })).toHaveAttribute(
      "href",
      "/calendar?month=1405-07&kinds=start",
    );
    expect(screen.getByRole("link", { name: c.next })).toHaveAttribute("href", "/calendar?month=1405-09&kinds=start");
    expect(screen.queryByRole("link", { name: c.thisMonth })).toBeNull();
    unmount();
    inEnglish(
      <MonthNav
        view={monthView({ jy: 1405, jm: 9 })}
        kinds={["start", "signing_deadline", "check_in", "probation_due", "tasks_due"]}
        thisMonth="1405-08"
      />,
    );
    expect(screen.getByRole("heading", { name: "Azar 1405" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: en.calendar.thisMonth })).toHaveAttribute(
      "href",
      "/calendar?month=1405-08",
    );
    expect(screen.getByRole("link", { name: en.calendar.next })).toHaveAttribute("href", "/calendar?month=1405-10");
  });

  it("filters by kind with links: one kind alone first, then each on and off", () => {
    const all = ["start", "signing_deadline", "check_in", "probation_due", "tasks_due"] as const;
    const { unmount } = renderFa(<KindFilter month="1405-08" kinds={all} available={all} />);
    const nav = screen.getByRole("navigation", { name: c.filter });
    expect(within(nav).getByRole("link", { name: c.all })).toHaveAttribute("aria-current", "true");
    expect(within(nav).getByRole("link", { name: c.kinds.check_in })).toHaveAttribute(
      "href",
      "/calendar?month=1405-08&kinds=check_in",
    );
    unmount();

    const narrowed = renderFa(<KindFilter month="1405-08" kinds={["start", "check_in"]} available={all} />);
    const links = within(screen.getByRole("navigation", { name: c.filter }));
    expect(links.getByRole("link", { name: c.all })).not.toHaveAttribute("aria-current");
    expect(links.getByRole("link", { name: c.all })).toHaveAttribute("href", "/calendar?month=1405-08");
    expect(links.getByRole("link", { name: c.kinds.start })).toHaveAttribute("aria-current", "true");
    expect(links.getByRole("link", { name: c.kinds.start })).toHaveAttribute(
      "href",
      "/calendar?month=1405-08&kinds=check_in",
    );
    expect(links.getByRole("link", { name: c.kinds.tasks_due })).toHaveAttribute(
      "href",
      "/calendar?month=1405-08&kinds=start%2Ccheck_in%2Ctasks_due",
    );
    narrowed.unmount();

    // switching the last kind off, or the last missing one on, is "all" again
    const last = renderFa(<KindFilter month="1405-08" kinds={["start"]} available={["start", "tasks_due"]} />);
    const two = within(screen.getByRole("navigation", { name: c.filter }));
    expect(two.getAllByRole("link")).toHaveLength(3);
    expect(two.getByRole("link", { name: c.kinds.start })).toHaveAttribute("href", "/calendar?month=1405-08");
    expect(two.getByRole("link", { name: c.kinds.tasks_due })).toHaveAttribute("href", "/calendar?month=1405-08");
    last.unmount();
    expect(calendarHref("1405-08", ["tasks_due"])).toBe("/calendar?month=1405-08&kinds=tasks_due");
  });

  it("shows the week ahead on the dashboard: today first, a holiday, and what each day holds", () => {
    const week = ["2026-11-12", "2026-11-13", "2026-11-14", "2026-11-15", "2026-11-16", "2026-11-17", "2026-11-18"];
    renderFa(<WeekAhead days={week} data={data} />);
    const days = screen.getAllByRole("listitem").filter((item) => item.dataset.day);
    expect(days.map((day) => day.dataset.day)).toEqual(week);
    expect(days[0]).toHaveAttribute("aria-current", "date");
    expect(within(days[0] as HTMLElement).getByText(c.today)).toBeInTheDocument();
    expect(within(days[1] as HTMLElement).getByText("جمعه")).toBeInTheDocument();
    const busy = within(days[2] as HTMLElement);
    expect(
      busy
        .getAllByRole("link")
        .slice(0, 3)
        .map((link) => link.getAttribute("href")),
    ).toEqual(["/new-hires/nh_1", "/new-hires/nh_2", "/new-hires/nh_1/check-ins"]);
    expect(busy.getByRole("link", { name: "۲ مورد دیگر" })).toHaveAttribute("href", "/calendar#day-2026-11-14");
    const holiday = within(days[4] as HTMLElement);
    expect(holiday.getByText("تعطیلی شرکت")).toBeInTheDocument();
    expect(holiday.getByText("دوشنبه")).toHaveClass("text-danger-fg");
    expect(within(days[6] as HTMLElement).getByRole("link")).toHaveAttribute("href", "/probation/prb_1");
    expect(within(days[3] as HTMLElement).queryByRole("link")).toBeNull();
  });

  it("reads in English with Jalali months and Latin digits", () => {
    inEnglish(
      <>
        <MonthGrid view={view} data={data} />
        <Agenda view={view} data={data} />
      </>,
    );
    expect(screen.getByRole("table", { name: "Calendar of Aban 1405" })).toBeInTheDocument();
    expect(screen.getByText("Day-30 check-in opens")).toBeInTheDocument();
    expect(screen.getByText("2 forms waiting")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "2 more" })).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "3 tasks due" }).length).toBeGreaterThan(0);
  });
});
