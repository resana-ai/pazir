import { screen } from "@testing-library/react";
import { createTranslator } from "next-intl";
import { describe, expect, it, vi } from "vitest";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";
import { renderEn, renderFa } from "@/test-utils";
import { ReviewQueue, reviewParams } from "./review-queue";

const runtime = vi.hoisted(() => ({ locale: "en" as "en" | "fa" }));
vi.mock("next-intl/server", () => ({
  getLocale: async () => runtime.locale,
  getTranslations: async (namespace: "reviewQueue" | "status.source") =>
    createTranslator({ locale: runtime.locale, messages: runtime.locale === "fa" ? fa : en, namespace }),
}));

async function show(lang: "en" | "fa", params: Record<string, string>, kind: "drafts" | "signatures", count: number) {
  runtime.locale = lang;
  const element = await ReviewQueue({ filters: reviewParams(params, kind), count, children: "Queue contents" });
  return (lang === "en" ? renderEn : renderFa)(element);
}

function target(text: string) {
  const href = screen.getByRole("link", { name: text }).getAttribute("href");
  if (!href) throw new Error("Missing link destination");
  return new URL(href, "http://localhost");
}

describe("HR review queue", () => {
  it("preserves the source and text through both directions and resets the first page", async () => {
    await show("en", { q: "  تیم 1 ", source: "kadr", page: "2", first: "employee" }, "drafts", 41);
    expect(screen.getByRole("searchbox")).toHaveValue("تیم 1");
    expect(screen.getByRole("combobox")).toHaveValue("kadr");
    expect(screen.getByText("21–40 of 41")).toBeVisible();
    expect(Object.fromEntries(target("Previous").searchParams)).toEqual({ q: "تیم 1", source: "kadr" });
    expect(Object.fromEntries(target("Next").searchParams)).toEqual({ q: "تیم 1", source: "kadr", page: "3" });
    expect(target("Clear").search).toBe("");
  });

  it("keeps signing order when a teammate empties the last page", async () => {
    await show("fa", { first: "employer", page: "3", source: "kadr", focus: "other" }, "signatures", 22);
    expect(screen.getByRole("combobox")).toHaveValue("employer");
    expect(screen.getByText(fa.reviewQueue.changed)).toBeVisible();
    expect(screen.queryByText("Queue contents")).toBeNull();
    const link = target(fa.reviewQueue.goBack);
    expect(link.pathname).toMatch(/\/signatures$/);
    expect(Object.fromEntries(link.searchParams)).toEqual({ first: "employer", page: "2" });
  });

  it("keeps focused records separate from the ordinary empty queue", async () => {
    const view = await show("en", { focus: "owned" }, "drafts", 0);
    expect(screen.getByText(en.reviewQueue.noLongerPending)).toBeVisible();
    expect(screen.queryByRole("search")).toBeNull();
    expect(target(en.reviewQueue.showAll).search).toBe("");
    view.unmount();
    const focused = await show("fa", { focus: "owned" }, "drafts", 1);
    expect(screen.getByText(fa.reviewQueue.focused)).toBeVisible();
    expect(screen.getByText("Queue contents")).toBeVisible();
    focused.unmount();
    await show("en", { q: "test" }, "drafts", 0);
    expect(screen.getByText(en.reviewQueue.noMatches)).toBeVisible();
  });

  it("distinguishes the first and final page without offering dead navigation", async () => {
    const first = await show("en", {}, "signatures", 23);
    expect(screen.queryByText("Previous")).toBeNull();
    expect(target("Next").search).toBe("?page=2");
    first.unmount();
    await show("fa", { page: "2", first: "employee" }, "signatures", 23);
    expect(screen.queryByText(fa.reviewQueue.next)).toBeNull();
    expect(target(fa.reviewQueue.previous).search).toBe("?first=employee");
    expect(screen.getByText("۲۱ تا ۲۳ از ۲۳")).toBeVisible();
  });

  it("ignores repeated, invalid and unrelated inputs and bounds offsets", () => {
    expect(reviewParams({ q: ["a", "b"], page: "-1", source: "other", first: "employee" }, "drafts")).toMatchObject({
      q: "",
      page: 1,
      offset: 0,
      source: undefined,
      order: undefined,
    });
    expect(reviewParams({ page: "999999", q: "a".repeat(120), focus: "f".repeat(80) }, "drafts")).toMatchObject({
      q: "a".repeat(100),
      focus: "f".repeat(40),
      offset: 10_000_000,
    });
  });
});
