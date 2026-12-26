import { fireEvent, screen, within } from "@testing-library/react";
import { expect, it } from "vitest";
import en from "@/i18n/messages/en.json";
import { renderEn, renderFa } from "@/test-utils";
import GuideArt from "./guide-art";
import { ProductGuide } from "./product-guide";

it.each(["en", "fa"] as const)("matches the %s guide map and its keyboard destinations", (locale) => {
  const render = locale === "fa" ? renderFa : renderEn;
  const { container } = render(<GuideArt locale={locale} />);
  const map = container.querySelector("#resource-map");
  if (!map) throw new Error("Missing guide map");
  expect(map).toHaveAttribute("dir", locale === "fa" ? "rtl" : "ltr");
  expect(map.querySelector("svg.iso-scene")).toHaveAttribute("aria-hidden", "true");
  for (const section of ["handbook", "workflows", "api"]) {
    const link = map.querySelector("ol a[href$='section=" + section + "']");
    const pin = map.querySelector("[data-pin=" + section + "]");
    if (!link || !pin) throw new Error("Missing guide destination");
    expect(pin).toHaveAttribute("href", "/reference/index.html?lang=" + locale + "&section=" + section);
    expect(link.getAttribute("href")).toBe(pin.getAttribute("href"));
    fireEvent.focus(link);
    expect(pin).toHaveAttribute("data-near", "true");
    fireEvent.blur(link);
    expect(pin).not.toHaveAttribute("data-near");
    fireEvent.pointerEnter(pin);
    expect(link).toHaveAttribute("data-active", "true");
    fireEvent.pointerLeave(pin);
    expect(link).not.toHaveAttribute("data-active");
  }
  const first = map.querySelector("[data-pin=handbook]");
  const end = map.querySelector("[data-pin=api]");
  if (!first || !end) throw new Error("Missing end destinations");
  fireEvent.keyDown(first, { key: "End" });
  expect(end).toHaveFocus();
  fireEvent.keyDown(end, { key: "Home" });
  expect(first).toHaveFocus();
});

it("finds integration and API guides by keyword without stealing a text field shortcut", () => {
  renderEn(
    <>
      <ProductGuide />
      <textarea aria-label="Notes" />
    </>,
  );
  const index = within(screen.getByRole("complementary", { name: "Product guide" }));
  const input = index.getByRole("searchbox", { name: "Search this guide" });
  const notes = screen.getByRole("textbox", { name: "Notes" });
  notes.focus();
  fireEvent.keyDown(notes, { key: "/" });
  expect(notes).toHaveFocus();
  fireEvent.keyDown(document.body, { key: "/", altKey: true });
  expect(notes).toHaveFocus();
  fireEvent.keyDown(document.body, { key: "/" });
  expect(input).toHaveFocus();
  fireEvent.change(input, { target: { value: "Webhooks" } });
  expect(index.getByRole("link", { name: "Integrations" })).toHaveAttribute(
    "href",
    "/reference/index.html?lang=en&section=events",
  );
  fireEvent.change(input, { target: { value: "OpenAPI" } });
  expect(index.queryByRole("link", { name: "Integrations" })).toBeNull();
  const jump = index.getByRole("link", { name: "Product resources & API" });
  expect(jump).toHaveAttribute("href", "#resource-map");
  fireEvent.click(jump);
  expect(input).toHaveValue("");
  fireEvent.change(input, { target: { value: "no-result-333" } });
  expect(index.getByRole("status")).toHaveTextContent(en.home.workflow.empty);
});

it("pins one task, previews another, then clears both with Escape", () => {
  renderEn(<ProductGuide />);
  const copy = en.home.workflow;
  const task = screen.getByRole("button", { name: copy.task2.label });
  const preview = screen.getByRole("button", { name: copy.part1 });
  fireEvent.click(task);
  expect(task).toHaveAttribute("aria-pressed", "true");
  expect(screen.getByText(copy.step2.description)).toBeVisible();
  fireEvent.pointerEnter(preview);
  expect(screen.getByText(copy.step1.description)).toBeVisible();
  fireEvent.pointerLeave(preview);
  expect(screen.getByText(copy.step2.description)).toBeVisible();
  fireEvent.focus(preview);
  expect(screen.getByText(copy.step1.description)).toBeVisible();
  fireEvent.keyDown(preview, { key: "Escape" });
  expect(task).toHaveAttribute("aria-pressed", "false");
  expect(screen.getByText(copy.step0.description)).toBeVisible();
});
