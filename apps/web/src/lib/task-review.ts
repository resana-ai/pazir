import type { components } from "./api/schema";

export type ReviewTask = components["schemas"]["TaskOut"];
export type TaskViewer = {
  id: string;
  hr: boolean;
  manager: boolean;
  write: boolean;
  closed: boolean;
};
export type Queue = "all" | "overdue" | "today" | "week" | "waiting" | "closed";

export function permissions(task: ReviewTask, viewer: TaskViewer) {
  const lead = viewer.hr || viewer.manager;
  const fixed = task.kind === "personnel_file" || task.kind === "insurance_list_reminder";
  const mine = task.assignee_user_id === viewer.id;
  const edit = viewer.write && !viewer.closed && (lead || mine) && (!fixed || viewer.hr);
  return {
    edit,
    reschedule: edit && lead,
    reopen: edit && (lead || !task.completed_by || task.completed_by === viewer.id),
  };
}

export function accessItems(task: ReviewTask) {
  return task.access_items.flatMap(({ name, done }) =>
    typeof name === "string" ? [{ name, done: done === true }] : [],
  );
}

export function reviewTasks(items: ReviewTask[], today: string) {
  const byTemplate = new Map(items.filter((row) => row.template_task_id).map((row) => [row.template_task_id, row]));
  return items
    .map((task) => {
      const dependencies = task.depends_on.flatMap((ref) => {
        const other = byTemplate.get(ref);
        return !other || other.status === "pending" ? [other] : [];
      });
      const pending = task.status === "pending";
      const waiting = pending && (!task.active || dependencies.some((item) => item !== undefined));
      const overdue = pending && task.active && !!task.due_date && task.due_date < today;
      const due = pending && task.active && task.due_date === today;
      const queues: Queue[] = ["all"];
      if (!pending) queues.push("closed");
      if (waiting) queues.push("waiting");
      if (overdue) queues.push("overdue");
      if (due) queues.push("today");
      // Both fields are calendar days. Subtract UTC midnights, never browser-local instants.
      if (pending && task.due_date && task.new_hire?.start_date) {
        const offset = (Date.parse(task.due_date) - Date.parse(task.new_hire.start_date)) / 86_400_000;
        if (offset >= 0 && offset < 7) queues.push("week");
      }
      const priority = !pending ? 4 : overdue ? 0 : due ? 1 : waiting ? 3 : 2;
      return { task, dependencies, queues, priority, waiting };
    })
    .sort((a, b) => a.priority - b.priority || (a.task.due_date ?? "9999").localeCompare(b.task.due_date ?? "9999"));
}
