import { fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { CommandField, CommandPalette, CopilotStrip, copilotHref, suggestionsFor } from "@/components/command-palette";

const LINKS = [
  { href: "/dashboard", label: "Today" },
  { href: "/new-hires", label: "New hires" },
  { href: "/reports", label: "Reports" },
];
const CORE = "http://core.localhost:8080/copilot";

describe("CommandPalette", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("keeps the keyboard on search or close and returns focus to the opener", () => {
    render(
      <>
        <CommandField locale="en" copilot={false} />
        <CommandPalette product="pazira" locale="en" links={LINKS} />
      </>,
    );
    const open = screen.getByRole("button");
    open.focus();
    fireEvent.click(open);
    const search = screen.getByRole("combobox");
    const close = screen.getByRole("button", { name: "Close search" });
    fireEvent.keyDown(search, { key: "Tab" });
    expect(close).toHaveFocus();
    fireEvent.keyDown(close, { key: "Tab", shiftKey: true });
    expect(search).toHaveFocus();
    fireEvent.click(close);
    expect(open).toHaveFocus();
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("opens with Ctrl+K and jumps to the page the person typed", () => {
    const go = vi.fn();
    render(<CommandPalette product="pazira" locale="en" links={LINKS} onNavigate={go} />);
    expect(screen.queryByRole("dialog")).toBeNull();
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    const dialog = screen.getByRole("dialog");
    const input = within(dialog).getByRole("combobox");
    expect(within(dialog).getAllByRole("option")).toHaveLength(3);
    fireEvent.change(input, { target: { value: "rep" } });
    expect(within(dialog).getAllByRole("option")).toHaveLength(1);
    fireEvent.keyDown(input, { key: "Enter" });
    expect(go).toHaveBeenCalledWith("/reports");
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("only offers pages outside the Resana Hire Stack", () => {
    render(<CommandPalette product="pazira" locale="en" links={LINKS} />);
    fireEvent.keyDown(window, { key: "k", metaKey: true });
    const kinds = screen.getAllByRole("option").map((option) => option.getAttribute("data-kind"));
    expect(new Set(kinds)).toEqual(new Set(["link"]));
    fireEvent.change(screen.getByRole("combobox"), { target: { value: "zzz" } });
    expect(screen.queryAllByRole("option")).toHaveLength(0);
    expect(screen.getByText("Nothing matches. Try another word.")).toBeInTheDocument();
  });

  it("opens from the top-bar field and hands a suggestion to Core's copilot", () => {
    const open = vi.spyOn(window, "open").mockImplementation(() => null);
    render(
      <>
        <CommandField locale="en" copilot />
        <CommandPalette url={CORE} product="pazira" locale="en" links={LINKS} />
      </>,
    );
    fireEvent.click(screen.getByRole("button", { name: "Ask Copilot or jump to a page…" }));
    const options = within(screen.getByRole("dialog")).getAllByRole("option");
    expect(options[0]?.getAttribute("aria-selected")).toBe("true");
    expect(options[0]?.getAttribute("data-kind")).toBe("ask");
    fireEvent.click(options[1] as HTMLElement);
    expect(open).toHaveBeenCalledWith(
      expect.stringMatching(/^http:\/\/core\.localhost:8080\/copilot\?from=pazira&lang=en/),
      "_blank",
      "noopener",
    );
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("asks what the person typed when no page matches", () => {
    const open = vi.spyOn(window, "open").mockImplementation(() => null);
    render(<CommandPalette url={CORE} product="pazira" locale="en" links={LINKS} />);
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    const input = screen.getByRole("combobox");
    fireEvent.change(input, { target: { value: "Who is waiting for me?" } });
    const options = screen.getAllByRole("option");
    expect(options).toHaveLength(1);
    expect(options[0]?.textContent).toContain("Who is waiting for me?");
    fireEvent.keyDown(input, { key: "Enter" });
    expect(open).toHaveBeenCalledWith(`${CORE}?from=pazira&lang=en`, "_blank", "noopener");
  });

  it("keeps a matching page ahead of asking, and the arrow keys reach the question", () => {
    const go = vi.fn();
    const open = vi.spyOn(window, "open").mockImplementation(() => null);
    render(<CommandPalette url={CORE} product="pazira" locale="en" links={LINKS} onNavigate={go} />);
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    const input = screen.getByRole("combobox");
    fireEvent.change(input, { target: { value: "new" } });
    const options = screen.getAllByRole("option");
    expect(options.map((option) => option.getAttribute("data-kind"))).toEqual(["link", "ask"]);
    fireEvent.keyDown(input, { key: "ArrowDown" });
    expect(screen.getAllByRole("option")[1]?.getAttribute("aria-selected")).toBe("true");
    fireEvent.keyDown(input, { key: "ArrowDown" });
    fireEvent.keyDown(input, { key: "ArrowUp" });
    fireEvent.keyDown(input, { key: "Enter" });
    expect(open).toHaveBeenCalledWith(`${CORE}?from=pazira&lang=en`, "_blank", "noopener");
    expect(go).not.toHaveBeenCalled();
  });

  it("closes on Escape and gives the focus back", () => {
    render(
      <>
        <CommandField locale="en" copilot={false} />
        <CommandPalette product="pazira" locale="en" links={LINKS} />
      </>,
    );
    const field = screen.getByRole("button", { name: "Jump to a page…" });
    field.focus();
    fireEvent.click(field);
    expect(screen.getByRole("combobox")).toHaveFocus();
    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(field).toHaveFocus();
  });

  it("speaks Persian and lays the menu out right to left", () => {
    render(
      <CommandPalette url={CORE} product="pazira" locale="fa" links={[{ href: "/reports", label: "گزارش‌ها" }]} />,
    );
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    const dialog = screen.getByRole("dialog", { name: "جست‌وجو و دستیار" });
    expect(dialog).toHaveAttribute("dir", "rtl");
    expect(within(dialog).getByRole("group", { name: "از دستیار رسانا بپرسید" })).toBeInTheDocument();
    expect(within(dialog).getByRole("group", { name: "برو به" })).toBeInTheDocument();
  });

  it("builds the link to Core's copilot", () => {
    expect(copilotHref("https://core.example.com/copilot", "pazira", "fa", " Who starts? ")).toBe(
      "https://core.example.com/copilot?from=pazira&lang=fa",
    );
    expect(copilotHref("https://core.example.com/copilot", "pazira", "en", "  ")).toBe(
      "https://core.example.com/copilot?from=pazira&lang=en",
    );
  });
  it("offers questions about the page the person is on", () => {
    expect(suggestionsFor("pazira", "en", "/new-hires")[0]).toBe(
      "Who starts in the next two weeks, and is anything still missing?",
    );
    expect(suggestionsFor("pazira", "en", "/settings")).toHaveLength(3);
    expect(suggestionsFor("pazira", "fa", "/new-hires")).toHaveLength(3);
    render(<CommandPalette url={CORE} product="pazira" locale="en" links={[]} pathname="/new-hires" />);
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    expect(within(screen.getByRole("dialog")).getAllByRole("option")[0]).toHaveTextContent(
      "Who starts in the next two weeks, and is anything still missing?",
    );
  });

  it("puts Copilot's questions for the page one click away in the strip", () => {
    render(<CopilotStrip url={CORE} product="pazira" locale="en" pathname="/new-hires" />);
    const links = within(screen.getByRole("navigation", { name: "Copilot suggests" })).getAllByRole("link");
    expect(links).toHaveLength(3);
    expect(links[0]).toHaveAttribute(
      "href",
      copilotHref(CORE, "pazira", "en", "Who starts in the next two weeks, and is anything still missing?"),
    );
  });

  it("asks in place when the Copilot dock is on the page", () => {
    const asked = vi.fn();
    const opened = vi.spyOn(window, "open").mockImplementation(() => null);
    const onAsk = (event: Event) => asked((event as CustomEvent).detail);
    window.addEventListener("resana:copilot-ask", onAsk);
    render(<CommandPalette url={CORE} product="pazira" locale="en" links={[]} pathname="/new-hires" inPlace />);
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    fireEvent.keyDown(within(screen.getByRole("dialog")).getByRole("combobox"), { key: "Enter" });
    expect(asked).toHaveBeenCalledWith({ goal: suggestionsFor("pazira", "en", "/new-hires")[0] });
    expect(opened).not.toHaveBeenCalled();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    window.removeEventListener("resana:copilot-ask", onAsk);
    opened.mockRestore();
  });

  it("briefs the page and asks from the strip without leaving it", () => {
    const asked = vi.fn();
    const onAsk = (event: Event) => asked((event as CustomEvent).detail);
    window.addEventListener("resana:copilot-ask", onAsk);
    render(<CopilotStrip url={CORE} product="pazira" locale="en" pathname="/new-hires" inPlace />);
    const strip = screen.getByRole("navigation", { name: "Copilot suggests" });
    expect(within(strip).queryByRole("link")).not.toBeInTheDocument();
    const toggle = within(strip).getByRole("button", { name: "Copilot suggests" });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(asked).not.toHaveBeenCalled();
    const chips = within(strip)
      .getAllByRole("button")
      .filter((button) => button !== toggle);
    expect(chips[0]).toHaveTextContent("Brief me on this page");
    fireEvent.click(chips[0]!);
    fireEvent.click(chips[1]!);
    expect(asked.mock.calls).toEqual([[{ brief: true }], [{ goal: suggestionsFor("pazira", "en", "/new-hires")[0] }]]);
    window.removeEventListener("resana:copilot-ask", onAsk);
  });

  it("leads the top-bar field with Ask Copilot and a question for the page", () => {
    render(<CommandField locale="en" copilot product="pazira" pathname="/new-hires" />);
    expect(screen.getByRole("button", { name: /Ask Copilot/ })).toHaveTextContent(
      "Who starts in the next two weeks, and is anything still missing?",
    );
  });
});
