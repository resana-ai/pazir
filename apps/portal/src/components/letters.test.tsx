import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { renderFa } from "@/test-utils";
import { LetterCard } from "./letter-card";

describe("my letters", () => {
  it("shows the letter with its kind, date, text and PDF", () => {
    renderFa(
      <LetterCard
        letter={{
          id: "ltr_1",
          kind: "probation_confirmed",
          published_at: "2026-10-22T08:00:00Z",
          body_html: '<article dir="rtl" lang="fa"><h1>نامه</h1><p>همکار گرامی</p></article>',
          pdf_url: "https://pazira.example/f/abc",
        }}
      />,
    );
    expect(screen.getByText("تأیید پایان دوره‌ی آزمایشی")).toBeInTheDocument();
    expect(screen.getByText("تاریخ نامه: ۳۰ مهر ۱۴۰۵")).toBeInTheDocument();
    expect(screen.getByText("همکار گرامی")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /دریافت PDF/ })).toHaveAttribute("href", "https://pazira.example/f/abc");
  });

  it("names an unknown kind by its code and leaves out what is missing", () => {
    renderFa(<LetterCard letter={{ id: "ltr_2", kind: "custom_kind" }} />);
    expect(screen.getByText("custom_kind")).toBeInTheDocument();
    expect(screen.queryByRole("link")).toBeNull();
  });
});
