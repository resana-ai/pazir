import { fireEvent, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { renderEn, renderFa, visits } from "@/test-utils";
import { TemplateReviewProgress } from "./template-review-progress";

it("refreshes the current version without changing the decision", () => {
  const router = visits();
  const view = renderEn(<TemplateReviewProgress received={1} mine pending />, { router });
  const state = screen.getByRole("status");
  expect(state).toHaveTextContent("1 of 2 legal approvals");
  expect(state).toHaveTextContent("You approved");
  fireEvent.click(screen.getByRole("button", { name: "Check for updates" }));
  expect(router.refreshed).toBe(1);
  expect(router.pushed).toEqual([]);
  view.rerender(<TemplateReviewProgress received={2} mine pending={false} />);
  expect(state).toHaveTextContent("2 of 2 legal approvals");
  expect(screen.queryByRole("button", { name: "Check for updates" })).toBeNull();
});

it("gives a different reviewer a Persian explanation of the outstanding action", () => {
  renderFa(<TemplateReviewProgress received={1} mine={false} pending />);
  const state = screen.getByRole("status");
  expect(state).toHaveTextContent("۱ از ۲ تأیید حقوقی");
  expect(state).toHaveTextContent("دو بازبین حقوقی");
  expect(state).not.toHaveTextContent("شما این نسخه را");
});
