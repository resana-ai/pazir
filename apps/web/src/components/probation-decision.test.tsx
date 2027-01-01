import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import { en, messages, renderEn, renderFa, toasted } from "@/test-utils";
import { ProbationDecision } from "./probation-decision";

const post = vi.fn();
vi.mock("@/lib/api/client", () => ({ api: async () => ({ POST: post }) }));
vi.mock("@/lib/session", () => ({ getMe: vi.fn(), roles: vi.fn() }));
vi.mock("next/cache", () => ({ revalidatePath: vi.fn() }));

const review = { reviewId: "review", due: "2026-12-30", maxDays: 2, proposed: null };
const endpoint = "/v1/probation-reviews/{review_id}/decision";

beforeEach(() => {
  post.mockReset().mockResolvedValue({ data: { final: false }, response: { ok: true } });
});

for (const [render, copy, digits] of [
  [renderEn, en, /[0-9]/],
  [renderFa, messages, /[۰-۹]/],
] as const) {
  it(`sends the selected day within the contract limit in the ${copy.probation.decide} dialog`, async () => {
    render(<ProbationDecision {...review} />);
    fireEvent.click(screen.getByRole("button", { name: copy.probation.decide }));
    const dialog = within(await screen.findByRole("alertdialog"));
    const decision = dialog.getByRole("combobox", { name: copy.probation.decision });
    const submit = dialog.getByRole("button", { name: copy.common.confirm });
    expect(decision).toHaveValue("confirm");
    fireEvent.change(decision, { target: { value: "extend" } });
    expect(submit).toBeDisabled();
    const date = dialog.getByRole("combobox", { name: copy.probation.extendUntil });
    const options = within(date).getAllByRole("option");
    expect(options.map((option) => option.getAttribute("value"))).toEqual(["", "2026-12-31", "2027-01-01"]);
    expect(options[2]).toHaveTextContent(digits);
    fireEvent.change(date, { target: { value: "2027-01-01" } });
    expect(submit).toBeEnabled();
    fireEvent.click(submit);
    await toasted(copy.probation.decided);
    expect(post).toHaveBeenCalledExactlyOnceWith(
      endpoint,
      expect.objectContaining({
        params: { path: { review_id: "review" } },
        body: { decision: "extend", extend_until: "2027-01-01", note: null },
      }),
    );
  });
}

it("shows the other reviewer's exact proposed day and retains it if recording fails", async () => {
  post.mockResolvedValueOnce({ response: { ok: false, statusText: "Try again" } });
  renderEn(<ProbationDecision {...review} proposed="2026-12-31" />);
  fireEvent.click(screen.getByRole("button", { name: en.probation.decide }));
  const dialog = within(await screen.findByRole("alertdialog"));
  fireEvent.change(dialog.getByRole("combobox"), { target: { value: "extend" } });
  const date = dialog.getByRole("combobox", { name: en.probation.extendUntil });
  expect(date).toBeDisabled();
  expect(date).toHaveValue("2026-12-31");
  const submit = dialog.getByRole("button", { name: en.common.confirm });
  fireEvent.click(submit);
  await toasted("Try again");
  expect(date).toHaveValue("2026-12-31");
  await waitFor(() => expect(submit).toBeEnabled());
  fireEvent.click(submit);
  await toasted(en.probation.decided);
  expect(post).toHaveBeenCalledTimes(2);
  for (const attempt of [1, 2]) {
    expect(post).toHaveBeenNthCalledWith(
      attempt,
      endpoint,
      expect.objectContaining({ body: { decision: "extend", extend_until: "2026-12-31", note: null } }),
    );
  }
});

it("drops a stale extension date when the reviewer chooses another decision", async () => {
  renderEn(<ProbationDecision {...review} />);
  fireEvent.click(screen.getByRole("button", { name: en.probation.decide }));
  const dialog = within(await screen.findByRole("alertdialog"));
  const decision = dialog.getByRole("combobox");
  fireEvent.change(decision, { target: { value: "extend" } });
  const date = dialog.getByRole("combobox", { name: en.probation.extendUntil });
  fireEvent.change(date, { target: { value: "2026-12-31" } });
  fireEvent.change(decision, { target: { value: "not_confirm" } });
  expect(dialog.getAllByRole("combobox")).toHaveLength(1);
  fireEvent.click(dialog.getByRole("button", { name: en.common.confirm }));
  await toasted(en.probation.decided);
  expect(post).toHaveBeenCalledExactlyOnceWith(
    endpoint,
    expect.objectContaining({ body: { decision: "not_confirm", extend_until: null, note: null } }),
  );
});

it("offers no extension on a contract with no additional days", async () => {
  renderFa(<ProbationDecision {...review} maxDays={0} />);
  fireEvent.click(screen.getByRole("button", { name: messages.probation.decide }));
  const dialog = within(await screen.findByRole("alertdialog"));
  expect(dialog.queryByRole("option", { name: messages.status.decision.extend })).toBeNull();
  expect(post).not.toHaveBeenCalled();
});
