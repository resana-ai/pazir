import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { copilotEndpoint, reviewHref } from "@/lib/copilot-link";
import { CollectionReview } from "./product-scene";
import { CopilotWorkflows } from "./copilot-workflows";

const endpoint = "https://core.example.com/copilot";
const org = "org_team1";
const props = {
  endpoint,
  org,
  locale: "fa",
  options: [{ value: "otpl_eng12", name: "Selected" }],
};

describe("Open Core for review", () => {
  it("has no action without a linked Core organisation and a safe endpoint", () => {
    const { rerender } = render(<CopilotWorkflows {...props} org={null} />);
    expect(screen.queryByRole("link")).toBeNull();
    rerender(<CopilotWorkflows {...props} endpoint={null} />);
    expect(screen.queryByRole("link")).toBeNull();
    expect(reviewHref(endpoint, "hire_123", "fa", "onboarding_preview")).toBeNull();
    expect(reviewHref(endpoint, "org_x&playbook=other", "en", "first_week")).toBeNull();
    for (const raw of [
      "javascript:alert()",
      "https://user@core.test/copilot",
      endpoint + "#old",
      endpoint + "?org=wrong",
      "http://core.example/copilot",
      "https://core.test/bad",
    ]) {
      expect(copilotEndpoint(raw)).toBeNull();
    }
    expect(copilotEndpoint("http://localhost:8899/copilot/")).toBe("http://localhost:8899/copilot");
  });

  it("only renders links, requires an explicit run in Core and respects language", () => {
    const { rerender } = render(<CopilotWorkflows {...props} />);
    const links = screen.getAllByRole("link");
    expect(links.map((link) => link.getAttribute("href"))).toEqual([
      endpoint + "?org=org_team1&lang=fa&playbook=onboarding_preview",
      endpoint + "?org=org_team1&lang=fa&playbook=first_week",
    ]);
    expect(screen.queryByRole("button")).toBeNull();
    for (const link of links) expect(link.getAttribute("rel")).toContain("noreferrer");
    rerender(<CopilotWorkflows {...props} locale="en" />);
    expect(links[0]?.getAttribute("href")).toContain("lang=en");
  });

  it("only applies selected context to eligible playbooks using the fragment", () => {
    render(<CopilotWorkflows {...props} />);
    const picker = screen.getByRole("combobox");
    fireEvent.change(picker, { target: { value: "otpl_eng12" } });
    const links = screen.getAllByRole("link").map((el) => new URL((el as HTMLAnchorElement).href));
    expect(links[0]?.hash).toBe("#onboarding_template_id=otpl_eng12");
    expect(links[1]?.hash).toBe("");
    expect(links[0]?.search).toBe("?org=org_team1&lang=fa&playbook=onboarding_preview");
    fireEvent.change(picker, { target: { value: "" } });
    expect(screen.getAllByRole("link")[0]?.getAttribute("href")).not.toContain("#");
    for (const value of [
      "candidate@example.com",
      "person_321",
      "0912 345 6789",
      "۰۹۱۲۳۴۵۶۷۸۹",
      "test#job=other",
      "role".repeat(40),
    ]) {
      expect(reviewHref(endpoint, org, "en", "onboarding_preview", value)).not.toContain("#");
    }
  });
});

describe("Collection Copilot shortcut", () => {
  it("opens only an organization-bound playbook without personal data or an automatic run", () => {
    const { rerender } = render(<CollectionReview endpoint={endpoint} org={org} locale="fa" />);
    const link = screen.getByRole("link");
    expect(link.getAttribute("href")).toBe(endpoint + "?org=" + org + "&lang=fa&playbook=first_week&guidance=risks");
    expect(link.getAttribute("rel")).toContain("noreferrer");
    rerender(<CollectionReview endpoint={endpoint} org={org} locale="en" />);
    expect(link.getAttribute("href")).toContain("&lang=en&");
    for (const invalid of [null, "local_123", "org_team&text=private"]) {
      rerender(<CollectionReview endpoint={endpoint} org={invalid} locale="en" />);
      expect(screen.queryByRole("link")).toBeNull();
    }
    rerender(<CollectionReview endpoint={null} org={org} locale="en" />);
    expect(screen.queryByRole("link")).toBeNull();
  });
});
