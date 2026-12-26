import { fireEvent, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import { reviseStart } from "@/lib/actions";
import type { components } from "@/lib/api/schema";
import { renderEn, renderFa, visits } from "@/test-utils";
import { StartReview } from "./start-review";

vi.mock("@/lib/actions", () => ({ reviseStart: vi.fn() }));
const current = "2026-12-28";
const next = "2027-01-04";
const preview = {
  current_start_date: current,
  start_date: next,
  version: 8,
  preview_sha256: "a".repeat(64),
  moving: [{ id: "one", title: "شروع کار", title_en: "First task", due_date: current, revised: next }],
  fixed_tasks: [{ id: "two", title: "جلسه", title_en: "Briefing", due_date: current, revised: null }],
  completed_count: 2,
  appointments: [
    { id: "1", title: "Introduction", starts_at: "2026-12-29T08:00:00Z", conflict: true },
    { id: "2", title: "Check-in", starts_at: "2027-01-07T09:00:00Z", conflict: false },
  ],
  signed: [{ id: "letter", kind: "agreement", term_start: current }],
  reminders_moved: 3,
  applied: false,
} satisfies components["schemas"]["StartReview"];

beforeEach(() => {
  vi.mocked(reviseStart).mockReset().mockResolvedValueOnce({ ok: true, data: preview });
});

async function ready(name: string) {
  await waitFor(() => expect(screen.getByRole("button", { name })).toBeEnabled());
}

const launch = <StartReview id="new-hire" current={current} />;
function click(name: string) {
  fireEvent.click(screen.getByRole("button", { name }));
}

it("only applies the reviewed change to the displayed version, keeping agreements and bookings separate", async () => {
  const router = visits();
  vi.mocked(reviseStart).mockResolvedValueOnce({ ok: true, data: { ...preview, applied: true } });
  renderEn(launch, { router });
  expect(screen.getByRole("button", { name: "Review first week" })).toBeDisabled();
  click("Postpone seven days");
  click("Review first week");
  expect(await screen.findByText(/First task/)).toBeVisible();
  expect(screen.getByText(/Briefing/)).toBeVisible();
  expect(screen.getByText(/Completed tasks unchanged/)).toHaveTextContent("2");
  expect(screen.getByText(/Rescheduled reminders/)).toHaveTextContent("3");
  expect(screen.getAllByText(/Rebook this separately/)).toHaveLength(1);
  expect(screen.getByText(/Review any amendment separately/)).toBeVisible();
  expect(reviseStart).toHaveBeenCalledExactlyOnceWith("new-hire", next, undefined);
  expect(router.refreshed).toBe(0);
  await ready("Confirm date change");
  click("Confirm date change");
  expect(await screen.findByText("Portal date updated.")).toBeVisible();
  expect(reviseStart).toHaveBeenLastCalledWith("new-hire", next, { version: 8, digest: preview.preview_sha256 });
  expect(router.refreshed).toBe(1);
});

it("returns to the original start after cancelling a Persian preview", async () => {
  renderFa(launch);
  click("یک هفته بعد");
  click("بررسی هفتهٔ اول");
  expect(await screen.findByText(/شروع کار/)).toBeVisible();
  expect(screen.getByText(/اصلاح قرارداد/)).toBeVisible();
  await ready("انصراف");
  click("انصراف");
  expect(screen.queryByText("تأیید تغییر تاریخ")).toBeNull();
  expect(screen.getByRole("button", { name: "بررسی هفتهٔ اول" })).toBeDisabled();
  expect(reviseStart).toHaveBeenCalledOnce();
});

it.each(["stale", "interrupted"])("requires a fresh review after a %s confirmation", async (reason) => {
  if (reason === "stale") vi.mocked(reviseStart).mockResolvedValueOnce({ ok: false, message: "Booking changed" });
  else vi.mocked(reviseStart).mockRejectedValueOnce(new Error("connection failure"));
  const router = visits();
  renderEn(launch, { router });
  click("Postpone seven days");
  click("Review first week");
  await ready("Confirm date change");
  click("Confirm date change");
  expect(await screen.findByText(/Review again before confirming/)).toHaveTextContent(
    reason === "stale" ? "Booking changed" : "Connection lost",
  );
  expect(screen.queryByText("Confirm date change")).toBeNull();
  await ready("Review first week");
  expect(router.refreshed).toBe(0);
  expect(reviseStart).toHaveBeenCalledTimes(2);
});
