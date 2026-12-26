import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("server-only", () => ({}));
vi.mock("next/headers", () => ({ cookies: async () => ({ get: () => ({ value: "token-1" }) }) }));
vi.mock("@/lib/session", () => ({ getMe: async () => ({ org_id: "org_12345" }) }));

import { CopilotInsights } from "@/components/copilot-insights";
import { CopilotLauncher } from "@/components/copilot-launcher";

describe("the dashboard's way to the assistant", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
    vi.unstubAllGlobals();
  });

  it("links to Core and never asks for the briefing Core no longer serves", async () => {
    vi.stubEnv("RESANA_HIRE_COPILOT_URL", "https://core.example.com/copilot");
    vi.stubEnv("RESANA_CORE_URL", "https://core.example.com");
    const fetcher = vi.fn();
    vi.stubGlobal("fetch", fetcher);
    render((await CopilotInsights({ product: "pazira", locale: "en" }))!);
    expect(screen.getByRole("link", { name: "Ask Copilot" }).getAttribute("href")).toBe(
      "https://core.example.com/copilot?org=org_12345&lang=en",
    );
    expect(fetcher).not.toHaveBeenCalled();
  });

  it("speaks Persian on the Persian page", () => {
    render(<CopilotLauncher base="https://core.example.com/copilot" org="org_12345" locale="fa" />);
    expect(screen.getByRole("heading", { name: "دستیار رسانا" })).toBeTruthy();
    expect(screen.getByRole("link").getAttribute("href")).toContain("lang=fa");
  });

  it("shows nothing for an address that is not Core's assistant", async () => {
    vi.stubEnv("RESANA_HIRE_COPILOT_URL", "https://user:pass@core.example.com/copilot");
    expect(await CopilotInsights({ product: "pazira", locale: "en" })).toBeNull();
    const { container } = render(<CopilotLauncher base="https://core.example.com/copilot" org="none" locale="en" />);
    expect(container.innerHTML).toBe("");
  });
});
