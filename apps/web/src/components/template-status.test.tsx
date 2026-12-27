import { screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { renderEn, renderFa } from "@/test-utils";
import { TemplateStatus } from "./status";

it("distinguishes available stock text from organizational approval", () => {
  const view = renderEn(<TemplateStatus base value="approved" />);
  expect(screen.getByText("Needs legal review")).toBeVisible();
  expect(screen.queryByText("Approved")).toBeNull();
  view.rerender(<TemplateStatus base={false} value="approved" />);
  expect(screen.getByText("Approved")).toBeVisible();
  expect(screen.queryByText("Needs legal review")).toBeNull();
  view.rerender(<TemplateStatus base value="retired" />);
  expect(screen.getByText("No longer used")).toBeVisible();
});

it("retains the Persian in-review state for an organization’s own draft", () => {
  const view = renderFa(<TemplateStatus base value="approved" />);
  expect(screen.getByText("نیاز به بررسی حقوقی")).toBeVisible();
  expect(screen.queryByText("تأییدشده")).toBeNull();
  view.rerender(<TemplateStatus base={false} value="in_review" />);
  expect(screen.getByText("در بررسی حقوقی")).toBeVisible();
});
