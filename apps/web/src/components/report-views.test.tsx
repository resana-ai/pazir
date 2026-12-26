import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { en, messages, renderEn, renderFa } from "@/test-utils";
import { DownloadCsv } from "./download-csv";
import { ReportView } from "./report-views";

const r = messages.reports;

describe("report pages", () => {
  it("draws the overview with Persian digits and labelled bars", () => {
    renderFa(
      <ReportView
        name="overview"
        data={{
          starting_this_week: 2,
          withdrawn: 1,
          day_one_ready_ratio: 0.5,
          median_days_to_signed_contract: null,
          by_status: { invited: 3, draft: 1 },
          by_readiness: {},
        }}
      />,
    );
    expect(screen.getByText(r.startingThisWeek).parentElement?.parentElement).toHaveTextContent("۲");
    expect(screen.getByText("۵۰٪")).toBeInTheDocument();
    expect(screen.getByRole("table", { name: r.byStatus })).toHaveTextContent(messages.status.newHire.invited);
    expect(screen.getByText(r.noData)).toBeInTheDocument();
  });

  it("lists who is starting with what each still lacks", () => {
    renderFa(
      <ReportView
        name="readiness"
        data={{
          counts: { at_risk: 1 },
          rows: [
            {
              new_hire_id: "nh_1",
              name_fa: "نیلوفر رضایی",
              position_title: "حسابدار",
              start_date: "2026-11-03",
              readiness: "at_risk",
              gaps: ["contract_not_signed", "unknown_gap"],
            },
          ],
        }}
      />,
    );
    expect(screen.getByRole("link", { name: "نیلوفر رضایی" })).toHaveAttribute("href", "/new-hires/nh_1");
    expect(screen.getByText(r.gap.contract_not_signed)).toBeInTheDocument();
    expect(screen.getByText("unknown_gap")).toBeInTheDocument();
  });

  it("shows tasks by team, probation reviews and decisions", () => {
    const { unmount } = renderFa(
      <ReportView
        name="tasks"
        data={{
          on_time_ratio: 0.75,
          rows: [{ department: "مالی", owner_role: "it", total: 4, done: 3, overdue: 1, on_time_ratio: 0.67 }],
        }}
      />,
    );
    expect(screen.getByText(messages.status.role.it)).toBeInTheDocument();
    expect(screen.getByText("۶۷٪")).toBeInTheDocument();
    unmount();
    renderFa(
      <ReportView
        name="probation"
        data={{
          decided_on_time_ratio: null,
          upcoming: [{ review_id: "pr_1", name_fa: "سمانه کاظمی", due_date: "2026-12-20", status: "open" }],
          decided: { confirm: 2 },
        }}
      />,
    );
    expect(screen.getByRole("link", { name: "سمانه کاظمی" })).toHaveAttribute("href", "/probation/pr_1");
    expect(screen.getByRole("table", { name: r.decisions })).toHaveTextContent(messages.status.decision.confirm);
  });

  it("shows contracts and documents in English too", () => {
    const { unmount } = renderEn(
      <ReportView
        name="contracts"
        data={{ by_status: { sent: 1 }, median_hours_to_sign: 26.4, methods: { otp: 2 }, declined: 0 }}
      />,
    );
    expect(screen.getByText("26.4")).toBeInTheDocument();
    expect(screen.getByRole("table", { name: en.reports.methods })).toHaveTextContent("One-time code");
    unmount();
    renderEn(
      <ReportView
        name="documents"
        data={{ completeness: 1, with_mismatch: 0, correction_requests: 2, by_status: { accepted: 5 } }}
      />,
    );
    expect(screen.getByText("100%")).toBeInTheDocument();
    expect(screen.getByRole("table", { name: en.reports.byStatus })).toHaveTextContent("Accepted");
  });

  it("hides check-in averages of small groups and shows the rest", () => {
    const { unmount } = renderFa(
      <ReportView
        name="check-ins"
        data={{
          min_group: 5,
          milestones: {
            d30: { sent: 1, response_rate: 1, aggregate: { respondents: 1, hidden: true } },
            d60: {
              sent: 6,
              response_rate: 0.83,
              aggregate: { respondents: 5, hidden: false, means: { role_clarity: 4.2 } },
            },
          },
        }}
      />,
    );
    const d30 = screen.getByRole("heading", { name: messages.status.milestone.d30 }).closest("[data-slot=card]");
    expect(within(d30 as HTMLElement).getByText(/۵/)).toBeInTheDocument();
    expect(screen.getByRole("table", { name: r.means })).toHaveTextContent("role_clarity");
    unmount();
    renderFa(<ReportView name="check-ins" data={{ milestones: {} }} />);
    expect(screen.getByText(r.noData)).toBeInTheDocument();
  });

  // the browser saves the file: e2e/reports.spec.ts downloads one for real, and csv.test.ts checks
  // what goes in it
  it("offers what is shown as a CSV", () => {
    renderFa(
      <DownloadCsv
        filename="pazira-tasks.csv"
        rows={[
          ["metric", "value"],
          ["on_time_ratio", 0.5],
        ]}
        label={r.csv}
      />,
    );
    expect(screen.getByRole("button", { name: r.csv })).toBeEnabled();
  });
});
