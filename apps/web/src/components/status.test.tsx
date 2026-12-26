import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { messages, renderFa } from "@/test-utils";
import { daysUntil, Day } from "./day";
import { StatusBadge, toneOf } from "./status";

describe("status badges and dates", () => {
  it("maps lifecycles to tones and Persian labels", () => {
    expect(toneOf("readiness", "blocked")).toBe("danger");
    expect(toneOf("contract", "completed")).toBe("success");
    expect(toneOf("document", "unknown")).toBe("neutral");
    renderFa(
      <>
        <StatusBadge kind="newHire" value="preboarding" />
        <StatusBadge kind="contract" value="made_up" />
      </>,
    );
    expect(screen.getByText(messages.status.newHire.preboarding)).toBeInTheDocument();
    expect(screen.getByText("made_up")).toBeInTheDocument();
  });

  it("shows Jalali dates in a time element and counts days in Tehran", () => {
    renderFa(
      <>
        <Day value="2026-11-03" />
        <Day value={null} />
        <Day value="2026-11-03T08:30:00Z" withTime />
      </>,
    );
    const times = document.querySelectorAll("time");
    expect(times[0]).toHaveAttribute("dateTime", "2026-11-03");
    expect(times[0]?.textContent).toMatch(/۱۴۰۵/);
    expect(screen.getByText("—")).toBeInTheDocument();
    expect(daysUntil("2026-11-03", new Date("2026-10-22T12:00:00Z"))).toBe(12);
    expect(daysUntil("2026-10-21", new Date("2026-10-22T12:00:00Z"))).toBe(-1);
  });
});
