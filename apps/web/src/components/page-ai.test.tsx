import { act, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { PageInsight, PageSort } from "@/components/page-ai";

vi.mock("server-only", () => ({}));

function page() {
  return render(
    <main>
      <PageInsight locale="en" surface="list" task="summarize" context={{ rows: 2 }} />
      <PageSort
        locale="en"
        surface="list"
        options={[{ value: "new", title: "New" }]}
        items={[{ id: "1", text: "First row" }]}
      >
        <p>First row</p>
      </PageSort>
    </main>,
  );
}

describe("the assistant's parts of a page", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
    vi.unstubAllGlobals();
  });

  it("leave the page as it is without Core's assistant address", () => {
    const fetcher = vi.fn();
    vi.stubGlobal("fetch", fetcher);
    vi.stubEnv("RESANA_COPILOT_URL", "");
    const { container } = page();
    expect(container.innerHTML).toBe("<main><p>First row</p></main>");
    expect(fetcher).not.toHaveBeenCalled();
  });

  it("keeps the original row while both AI reads are pending and after both fail", async () => {
    const pending = new Map<string, (response: Response) => void>();
    vi.stubGlobal(
      "fetch",
      (url: string) =>
        new Promise<Response>((resolve) => {
          pending.set(url, resolve);
        }),
    );
    vi.stubEnv("RESANA_COPILOT_URL", "https://core.example.com/copilot");
    page();
    const row = screen.getByText("First row");
    expect(row).toBeVisible();
    expect(screen.getByRole("region", { name: "AI read" })).toHaveAttribute("aria-busy", "true");
    expect([...pending.keys()].sort()).toEqual(["/api/copilot/assist", "/api/copilot/classify"]);
    await act(async () => {
      for (const finish of pending.values()) finish(new Response("{}", { status: 503 }));
    });
    expect(screen.queryByRole("region", { name: "AI read" })).not.toBeInTheDocument();
    expect(screen.getByText("First row")).toBe(row);
  });
});
