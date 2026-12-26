import { fireEvent, screen, waitFor } from "@testing-library/react";
import { expect, it } from "vitest";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";
import { renderEn, renderFa } from "@/test-utils";
import { chapters } from "./feature-chapters";
import { PublicNav } from "./public-nav";

it("filters onboarding resources across languages, clears once, then restores summary focus", async () => {
  const { container } = renderEn(<PublicNav next="/drafts?source=kadr" />);
  const summary = screen.getByText("Onboarding");
  const menu = summary.closest("details");
  expect(menu).toBeTruthy();
  fireEvent.keyDown(summary, { key: "ArrowDown", altKey: true });
  expect(menu?.open).toBe(false);
  fireEvent.keyDown(summary, { key: "ArrowDown" });
  const input = screen.getByRole("searchbox", { name: "Search features" });
  expect(input).toHaveFocus();
  fireEvent.change(input, { target: { value: "noresult-9999" } });
  expect(screen.getByText("No matching features.")).toBeVisible();
  fireEvent.change(input, { target: { value: chapters[0]!.fa } });
  const match = screen.getByRole("link", { name: chapters[0]!.en });
  expect(match).toHaveAttribute("href", "/reference/index.html?lang=en&section=handbook&item=hire-intake");
  fireEvent.keyDown(input, { key: "End" });
  expect(input).toHaveFocus();
  fireEvent.keyDown(input, { key: "ArrowDown" });
  expect(match).toHaveFocus();
  fireEvent.keyDown(match, { key: "Escape" });
  expect(input).toHaveFocus();
  expect(input).toHaveValue("");
  expect(menu?.open).toBe(true);
  fireEvent.keyDown(input, { key: "Escape" });
  await waitFor(() => expect(menu?.open).toBe(false));
  expect(summary).toHaveFocus();
  const href = container.querySelector("a.language")?.getAttribute("href");
  if (!href) throw new Error("Missing language destination");
  expect(new URL(href, "http://localhost").searchParams.get("next")).toBe("/drafts?source=kadr");
});

it("wraps both directions in the Persian disclosure and keeps the documentation route", async () => {
  const { container } = renderFa(<PublicNav docs />);
  const summary = screen.getByText("ورود نیرو");
  const menu = summary.closest("details");
  if (!menu) throw new Error("Missing disclosure");
  fireEvent.keyDown(summary, { key: "ArrowUp" });
  const links = [...menu.querySelectorAll("a[href]")];
  const last = links[links.length - 1];
  if (!last || !links[0]) throw new Error("Missing resource destination");
  expect(last).toHaveFocus();
  fireEvent.keyDown(last, { key: "ArrowDown" });
  const input = screen.getByRole("searchbox");
  expect(input).toHaveFocus();
  fireEvent.keyDown(input, { key: "ArrowUp" });
  expect(last).toHaveFocus();
  fireEvent.keyDown(last, { key: "Home" });
  expect(input).toHaveFocus();
  fireEvent.keyDown(input, { key: "ArrowDown" });
  expect(links[0]).toHaveFocus();
  fireEvent.keyDown(links[0], { key: "End" });
  expect(last).toHaveFocus();
  fireEvent.pointerDown(document.body);
  await waitFor(() => expect(menu.open).toBe(false));
  expect(container.querySelector("a.language")).toHaveAttribute("href", "/en/docs");
  const apiLinks = screen.getAllByRole("link", { name: "مستندات توسعه‌دهندگان" });
  expect(apiLinks).toHaveLength(2);
  for (const link of apiLinks) expect(link).toHaveAttribute("href", "/reference/index.html?lang=fa&section=api");
});

it.each([
  ["en", en, renderEn],
  ["fa", fa, renderFa],
] as const)("%s clears focus and previously typed text on outside navigation", async (_, messages, draw) => {
  const { container } = draw(<PublicNav />);
  const summary = container.querySelector("summary");
  const language = container.querySelector("a.language");
  if (!summary || !language) throw new Error("Missing navigation");
  const menu = summary.closest("details");
  fireEvent.keyDown(summary, { key: "ArrowDown" });
  const input = screen.getByRole("searchbox");
  fireEvent.change(input, { target: { value: "xyz" } });
  fireEvent.blur(input, { relatedTarget: language });
  expect(menu?.open).toBe(false);
  await waitFor(() => expect(input).toHaveValue(""));
  fireEvent.keyDown(summary, { key: "ArrowDown" });
  expect(screen.getByRole("link", { name: messages.home.workflow.guide })).toHaveAttribute(
    "href",
    expect.stringContaining("#workflow"),
  );
});
