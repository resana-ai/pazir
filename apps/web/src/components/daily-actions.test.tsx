import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { describe, expect, it } from "vitest";

import { DailyActions, actionCsv, type ActionGroup } from "./daily-actions";

const records = Array.from({ length: 5 }, (_, index) => ({
  href: "/tasks?record=private_" + index,
  title: "Private name " + index,
  detail: "private@company.example",
  date: "2026-06-15",
}));
const groups: ActionGroup[] = [
  { code: "done", label: "Completed", action: "Open", items: [] },
  { code: "due", label: "Due now", action: "Review", items: records, partial: true },
  { code: "blocked", label: "Blocked", action: "Check", items: [], unavailable: true },
];

function show(locale: string) {
  render(
    <NextIntlClientProvider locale={locale} timeZone="Asia/Tehran" messages={{}}>
      <DailyActions heading="Work" groups={groups} />
    </NextIntlClientProvider>,
  );
}

/** Chooses a day from the calendar behind a date field. */
function pick(field: RegExp, iso: string) {
  fireEvent.click(screen.getByLabelText(field, { selector: "button" }));
  const day = () => document.querySelector(`button[data-iso="${iso}"]`);
  for (let back = 0; back < 60 && !day(); back += 1) {
    fireEvent.click(screen.getByRole("button", { name: /Previous month|ماه قبل/ }));
  }
  fireEvent.click(day() as Element);
}

describe("Daily action lists", () => {
  it.each(["en", "fa"])("returns from advanced filters without clearing choices in %s", (locale) => {
    show(locale);
    const fa = locale === "fa";
    const trigger = screen.getByRole("button", { name: fa ? "فیلترهای پیشرفته" : "Advanced filters" });
    fireEvent.click(trigger);
    const order = screen.getByRole("combobox");
    order.focus();
    fireEvent.change(order, { target: { value: "title" } });
    expect(fireEvent.keyDown(order, { key: "Escape" })).toBe(false);
    expect(document.activeElement).toBe(trigger);
    expect(trigger.getAttribute("aria-expanded")).toBe("false");
    expect(fireEvent.keyDown(trigger, { key: "Escape" })).toBe(true);
    fireEvent.click(trigger);
    expect((screen.getByRole("combobox") as HTMLSelectElement).value).toBe("title");
    const reset = screen.getByRole("button", { name: fa ? "حذف همهٔ فیلترها" : "Reset filters" });
    reset.focus();
    fireEvent.click(reset);
    expect(document.activeElement).toBe(trigger);
    expect((screen.getByRole("combobox") as HTMLSelectElement).value).toBe("");
    const search = screen.getByRole("searchbox");
    fireEvent.change(search, { target: { value: "name 0" } });
    const remove = screen.getByRole("button", { name: fa ? "حذف name 0" : "Remove name 0" });
    remove.focus();
    fireEvent.click(remove);
    expect(document.activeElement).toBe(trigger);
    expect(screen.getAllByRole("link")).toHaveLength(4);
  });

  it("closes the calendar first and keeps the filter controls available", async () => {
    show("en");
    const trigger = screen.getByRole("button", { name: "Advanced filters" });
    fireEvent.click(trigger);
    const calendar = screen.getByLabelText(/Date · From/, { selector: "button" });
    fireEvent.click(calendar);
    fireEvent.keyDown(await screen.findByRole("grid"), { key: "Escape" });
    await waitFor(() => {
      expect(screen.queryByRole("grid")).toBeNull();
      expect(document.activeElement).toBe(calendar);
    });
    expect(trigger.getAttribute("aria-expanded")).toBe("true");
    fireEvent.keyDown(calendar, { key: "Escape" });
    expect(trigger.getAttribute("aria-expanded")).toBe("false");
    expect(document.activeElement).toBe(trigger);
  });

  it("starts on the first useful list and resets pagination when switching", () => {
    show("en");
    expect(screen.getAllByRole("link")).toHaveLength(4);
    expect(screen.getByText("Private name 0").closest("a")?.href).toContain("private_0");
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(screen.getAllByRole("link")).toHaveLength(1);
    expect(screen.getByText("Private name 4")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /Completed/ }));
    expect(screen.getByText(/Nothing to follow/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /Due now/ }));
    expect(screen.getAllByRole("link")).toHaveLength(4);
    expect(screen.getByText(/More records exist/)).toBeTruthy();
  });

  it("distinguishes an unavailable list from an empty list in Persian", () => {
    show("fa");
    expect(screen.getByText("خلاصهٔ CSV")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /Blocked/ }));
    expect(screen.getByText(/دریافت این فهرست/)).toBeTruthy();
    expect(screen.queryAllByRole("link")).toHaveLength(0);
  });

  it("exports machine categories and counts with no names, URLs, dates or formula cells", () => {
    const unsafe = { code: "=BAD()", label: "Private name", action: "Review", items: records };
    expect(actionCsv([...groups, unsafe])).toBe(
      "category,loaded_count,coverage\r\ndone,0,complete\r\ndue,5,partial\r\n" +
        "blocked,,unavailable\r\nother,5,complete\r\n",
    );
  });

  it("combines criteria and inclusive Tehran dates, removes individual chips, and resets", () => {
    const items = [
      {
        href: "/a",
        title: "کیان ۳",
        detail: "Review",
        criteria: { Team: ["Ops", "HR"] },
        date: "2026-06-14T21:30:00Z",
        searchTerms: ["React"],
      },
      { href: "/b", title: "Kian", detail: "Second", criteria: { Team: ["HR"] }, date: "2026-06-14" },
      { href: "/c", title: "Third", detail: "No date", criteria: { Team: ["Ops"] } },
    ];
    render(
      <NextIntlClientProvider locale="en" timeZone="Asia/Tehran" messages={{}}>
        <DailyActions heading="Review" groups={[{ code: "sample", label: "Team queue", action: "Open", items }]} />
      </NextIntlClientProvider>,
    );
    fireEvent.click(screen.getByRole("button", { name: "Advanced filters" }));
    fireEvent.change(screen.getByLabelText("Team"), { target: { value: "Ops" } });
    expect(screen.getAllByRole("link")).toHaveLength(2);
    pick(/Date · From/, "2026-06-15");
    pick(/Date · Through/, "2026-06-15");
    expect(screen.getAllByRole("link")).toHaveLength(1);
    fireEvent.change(screen.getByRole("searchbox"), { target: { value: "كيان 3 REACT" } });
    expect(screen.getByRole("link").getAttribute("href")).toMatch(/\/a$/);
    pick(/Date · Through/, "2026-06-14");
    expect(screen.getByText(/end date cannot/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /Remove Through/ }));
    fireEvent.change(screen.getByRole("searchbox"), { target: { value: "absent" } });
    expect(screen.getByText(/No matches/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Reset filters" }));
    expect(screen.getAllByRole("link")).toHaveLength(3);
  });

  it("resets the page for local search and clears filters when changing lists", () => {
    show("en");
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    fireEvent.change(screen.getByRole("searchbox"), { target: { value: "NAME 0" } });
    expect(screen.getByText("Private name 0")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /Completed/ }));
    fireEvent.click(screen.getByRole("button", { name: /Due now/ }));
    expect(screen.getAllByRole("link")).toHaveLength(4);
  });
});
