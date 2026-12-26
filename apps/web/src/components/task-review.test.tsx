import { fireEvent, screen } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import { addFollowUp, reviewTask } from "@/lib/actions";
import { permissions, reviewTasks, type ReviewTask } from "@/lib/task-review";
import { renderEn, renderFa } from "@/test-utils";
import { TaskFocus, TaskReview } from "./task-review";

vi.mock("@/lib/actions", () => ({ reviewTask: vi.fn(), addFollowUp: vi.fn() }));

const today = "2026-05-01";
const viewer = { id: "me", hr: true, manager: false, write: true, closed: false };
const task: ReviewTask = {
  id: "one",
  new_hire_id: "hire",
  template_task_id: "start",
  kind: "generic",
  source: "template",
  title_en: "Account review",
  title_fa: "بررسی دسترسی",
  owner_role: "hr",
  assignee_user_id: "me",
  gate: "none",
  active: true,
  due_date: "2026-04-30",
  required: true,
  depends_on: [],
  access_items: [{ name: "VPN", done: false }],
  checklist: [],
  status: "pending",
  escalation_level: 0,
  unassigned_fallback: false,
  created_at: "2026-04-28T15:00:00Z",
  version: 3,
};
const waiting = {
  ...task,
  id: "two",
  title_en: "Orientation",
  template_task_id: "end",
  depends_on: ["start"],
  due_date: today,
};
const props = { viewer, items: [waiting, task], hireId: "hire", today };

beforeEach(() => {
  vi.mocked(reviewTask).mockReset().mockResolvedValue({ ok: true });
  vi.mocked(addFollowUp).mockReset().mockResolvedValue({ ok: true });
});

it("counts late work and gates separately, showing blockers by name", () => {
  renderEn(<TaskReview {...props} />);
  fireEvent.click(screen.getByRole("button", { name: "Waiting 1" }));
  fireEvent.click(screen.getByText("Orientation"));
  expect(screen.getByText("Account review")).toBeVisible();
  expect(screen.getByRole("button", { name: "Confirm completion" })).toBeDisabled();
  expect(screen.getByRole("button", { name: "Today 1" })).toBeVisible();
});

it("saves only the edited fields with the original version", async () => {
  renderEn(<TaskReview {...props} />);
  fireEvent.click(screen.getByRole("button", { name: "Overdue 1" }));
  fireEvent.click(screen.getByText("Account review"));
  fireEvent.click(screen.getByRole("checkbox", { name: "VPN" }));
  fireEvent.change(screen.getByRole("textbox"), { target: { value: "Received access" } });
  fireEvent.click(screen.getByRole("button", { name: "Save changes" }));
  expect(await screen.findByText("Changes saved")).toBeVisible();
  expect(reviewTask).toHaveBeenCalledWith("one", 3, {
    notes: "Received access",
    access_items: [{ name: "VPN", done: true }],
  });
});

it("preserves local notes when another reviewer changed the task", async () => {
  vi.mocked(reviewTask).mockResolvedValue({ ok: false, code: "version_conflict" });
  renderEn(<TaskReview {...props} items={[task]} />);
  fireEvent.click(screen.getByText("Account review"));
  fireEvent.change(screen.getByRole("textbox"), { target: { value: "New note" } });
  fireEvent.click(screen.getByRole("button", { name: "Confirm completion" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(/Copy your notes/);
  expect(screen.getByRole("textbox")).toHaveValue("New note");
});

it("retains the manager and assignee restrictions for review, closure and reopening", () => {
  const member = { ...viewer, hr: false };
  expect(permissions(task, member).edit).toBe(true);
  expect(permissions(task, member).reschedule).toBe(false);
  expect(permissions({ ...task, completed_by: "other" }, member).reopen).toBe(false);
  expect(permissions({ ...task, kind: "personnel_file" }, { ...member, manager: true }).edit).toBe(false);
  expect(permissions(task, { ...viewer, closed: true }).edit).toBe(false);
  expect(permissions(task, { ...viewer, write: false }).edit).toBe(false);
});

it("does not count an inactive gated task as overdue and respects skipped prerequisites", () => {
  const rows = reviewTasks(
    [{ ...task, status: "skipped" }, waiting, { ...task, id: "three", template_task_id: "late", active: false }],
    today,
  );
  expect(rows[0]?.task.id).toBe("two");
  expect(rows[0]?.waiting).toBe(false);
  expect(rows.some((entry) => entry.queues.includes("overdue"))).toBe(false);
});

it("adds a Persian reminder for the reviewing person with the selected date and a request key", async () => {
  renderFa(<TaskReview {...props} items={[]} />);
  fireEvent.click(screen.getByRole("button", { name: "پیگیری جدید" }));
  fireEvent.change(screen.getByRole("textbox"), { target: { value: "هماهنگی" } });
  fireEvent.click(screen.getByRole("button", { name: "افزودن به کارهایم" }));
  expect(await screen.findByText("پیگیری به کارهای شما اضافه شد")).toBeVisible();
  expect(addFollowUp).toHaveBeenCalledWith("hire", "هماهنگی", today, expect.any(String));
});

it("lists only pending work due during the first seven calendar days, even across a month boundary", () => {
  const baseline = {
    ...task,
    new_hire: { id: "hire", name_fa: "نمونه", position_title: "Tester", start_date: "2026-04-30" },
  };
  const rows = reviewTasks(
    [
      baseline,
      { ...baseline, id: "prior", due_date: "2026-04-29" },
      { ...baseline, id: "seventh", due_date: "2026-05-06" },
      { ...baseline, id: "closed", status: "done" },
      { ...baseline, id: "later", due_date: "2026-05-07" },
    ],
    today,
  );
  expect(rows.filter(({ queues }) => queues.includes("week")).map(({ task }) => task.id)).toEqual(["one", "seventh"]);
});

it("opens a notification without loading private records for other tasks", () => {
  renderEn(<TaskFocus task={waiting} viewer={{ ...viewer, hr: false }} today={today} />);
  expect(screen.getByText("This prerequisite will be checked on save")).toBeVisible();
  expect(screen.queryByText("Account review")).toBeNull();
  expect(screen.queryByText("Due date")).toBeNull();
  expect(screen.getByRole("button", { name: "Confirm completion" })).toBeEnabled();
});
