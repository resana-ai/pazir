import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { CopilotBriefing } from "@/components/copilot-briefing";
import { askHref, sanitize } from "@/lib/briefing";

const BRIEFING = {
  headline: "Two new hires start next week.",
  items: [
    {
      title: "Finish Arman's documents",
      detail: "His ID card is missing.",
      goal: "Remind Arman to upload his ID card",
    },
    { title: "", detail: "no title", goal: "skipped" },
  ],
};

describe("CopilotBriefing", () => {
  it("keeps only complete suggestions", () => {
    const clean = sanitize(BRIEFING);
    expect(clean?.items).toHaveLength(1);
    expect(sanitize({ headline: "", items: [] })).toBeNull();
    expect(sanitize("nope")).toBeNull();
  });

  it("builds the link that hands a suggestion to the copilot", () => {
    expect(askHref("https://core.example.com/copilot", "pazira", "en", "Who starts?")).toBe(
      "https://core.example.com/copilot?from=pazira&lang=en",
    );
  });

  it("lists the next steps, each a link to the copilot", () => {
    const briefing = sanitize(BRIEFING);
    if (!briefing) throw new Error("the briefing is complete");
    render(
      <CopilotBriefing briefing={briefing} copilot="https://core.example.com/copilot" product="pazira" lang="en" />,
    );
    expect(screen.getByRole("heading", { name: "Copilot briefing" })).toBeTruthy();
    expect(screen.getByText("Two new hires start next week.")).toBeTruthy();
    const link = screen.getByRole("link", { name: /Finish Arman's documents/ });
    expect(link.getAttribute("href")).not.toContain("goal=");
    expect(screen.getByRole("link", { name: "Ask Copilot" }).getAttribute("href")).toContain("from=pazira");
  });
});
