"use client";

import { Button } from "@resana/ui/button";
import { DatePicker } from "@resana/ui/date-picker";
import { Field } from "@resana/ui/field";
import { Input, Textarea } from "@resana/ui/input";
import { SectionTitle } from "@resana/ui/section-title";
import { CalendarPlus, Check, ChevronDown, LockKeyhole, RotateCcw } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useState, useTransition } from "react";
import { addFollowUp, reviewTask } from "@/lib/actions";
import { accessItems, permissions, reviewTasks, type Queue, type TaskViewer } from "@/lib/task-review";
import { Day } from "./day";
import { StatusBadge } from "./status";

type Row = ReturnType<typeof reviewTasks>[number];
type Props = {
  items: Row["task"][];
  viewer: TaskViewer;
  hireId: string;
  today: string;
};

function FollowUp({ hireId, today, saved }: Pick<Props, "hireId" | "today"> & { saved: () => void }) {
  const fa = useLocale() === "fa";
  const [title, setTitle] = useState("");
  const [due, setDue] = useState<string | null>(today);
  const [error, setError] = useState("");
  const [pending, start] = useTransition();
  const [request, setRequest] = useState("");
  return (
    <form
      className="grid items-end gap-3 rounded-lg border border-line p-4 sm:grid-cols-[1fr_12rem_auto]"
      onSubmit={(event) => {
        event.preventDefault();
        if (pending || !due || !title.trim()) return;
        const key = request || crypto.randomUUID();
        setRequest(key);
        setError("");
        start(async () => {
          const result = await addFollowUp(hireId, title, due, key);
          if (result.ok) saved();
          else setError(result.message || (fa ? "پیگیری ثبت نشد" : "Could not add the follow-up"));
        });
      }}
    >
      <Field label={fa ? "پیگیری برای خودم" : "My follow-up"}>
        <Input
          name="follow_up"
          value={title}
          maxLength={300}
          required
          disabled={pending}
          onChange={(event) => {
            setTitle(event.target.value);
            setRequest("");
          }}
          placeholder={fa ? "مثلاً بررسی دسترسی به ابزارها" : "Check access to the team workspace"}
        />
      </Field>
      <Field label={fa ? "سررسید" : "Due date"}>
        <DatePicker
          value={due}
          disabled={pending}
          onChange={(value) => {
            setDue(value);
            setRequest("");
          }}
          clearable={false}
        />
      </Field>
      <Button type="submit" disabled={!title.trim() || !due} loading={pending}>
        {fa ? "افزودن به کارهایم" : "Add to my tasks"}
      </Button>
      {error && (
        <p role="alert" className="text-sm text-danger sm:col-span-3">
          {error}
        </p>
      )}
    </form>
  );
}

function TaskDetails({
  row,
  viewer,
  saved,
  expanded,
}: {
  row: Row;
  viewer: TaskViewer;
  saved: (message: string) => void;
  expanded?: boolean;
}) {
  const fa = useLocale() === "fa";
  const roles = useTranslations("status.role");
  const number = new Intl.NumberFormat(fa ? "fa" : "en");
  const { task, queues, dependencies, waiting } = row;
  const can = permissions(task, viewer);
  const open = task.status === "pending";
  const [notes, setNotes] = useState(task.notes || "");
  const [date, setDate] = useState(task.due_date ?? null);
  const [access, setAccess] = useState(() => accessItems(task));
  const [pending, start] = useTransition();
  const [error, setError] = useState("");
  const initial = accessItems(task);
  const edits = {
    ...(notes !== (task.notes ?? "") ? { notes: notes.trim() || null } : {}),
    ...(date !== (task.due_date ?? null) && can.reschedule ? { due_date: date } : {}),
    ...(access.some((item, index) => item.done !== initial[index]?.done) ? { access_items: access } : {}),
  };
  const changed = Object.keys(edits).length > 0;
  const update = (status?: "done" | "pending") => {
    if (pending) return;
    setError("");
    start(async () => {
      const result = await reviewTask(task.id, task.version, { ...edits, status });
      if (result.ok) {
        saved(
          status === "done"
            ? fa
              ? "کار تکمیل شد"
              : "Task completed"
            : status === "pending"
              ? fa
                ? "کار دوباره باز شد"
                : "Task reopened"
              : fa
                ? "تغییرات ذخیره شد"
                : "Changes saved",
        );
      } else {
        setError(
          result.code === "version_conflict"
            ? fa
              ? "این کار تغییر کرده است. یادداشت خود را کپی و صفحه را تازه کنید."
              : "This task has changed. Copy your notes and reload before saving again."
            : result.message || (fa ? "تغییرات ذخیره نشد" : "Could not save"),
        );
      }
    });
  };
  return (
    <details open={expanded} id={task.id} className="group scroll-mt-24">
      <summary className="flex cursor-pointer list-none items-center gap-3 py-4 text-sm focus-visible:outline-2">
        <div className="min-w-0 flex-1">
          <strong className="block break-words">{fa ? task.title_fa : task.title_en}</strong>
          <p className="mt-1 text-xs leading-5 text-muted">
            {roles.has(task.owner_role) ? roles(task.owner_role) : task.owner_role}
            {task.assignee_user_id === viewer.id && (fa ? " · من" : " · Me")}
            {task.required && (fa ? " · ضروری" : " · Required")}
            {waiting && (
              <span>
                {" "}
                · <LockKeyhole aria-hidden size={12} className="inline" /> {fa ? "در انتظار" : "Waiting"}
              </span>
            )}
            {access.length > 0 && (
              <span>
                {" "}
                · {fa ? "دسترسی" : "Access"} {number.format(initial.filter((x) => x.done).length)}/
                {number.format(access.length)}
              </span>
            )}
          </p>
        </div>
        <div className="text-end">
          {open && queues.includes("overdue") && (
            <p className="text-xs font-semibold text-danger">{fa ? "عقب‌افتاده" : "Overdue"}</p>
          )}
          {open && queues.includes("today") && <p className="text-xs font-semibold">{fa ? "امروز" : "Today"}</p>}
          {open ? <Day value={task.due_date} /> : <StatusBadge kind="task" value={task.status} />}
        </div>
        <ChevronDown size={16} aria-hidden className="shrink-0 group-open:rotate-180" />
      </summary>
      <div className="grid gap-4 border-s-2 border-line ps-4 pb-4 text-sm">
        {!task.active && open && (
          <p>{fa ? "با رسیدن به مرحلهٔ مربوطه فعال می‌شود." : "Opens when the hire reaches the required stage."}</p>
        )}
        {open && dependencies.length > 0 && (
          <div>
            <p className="font-medium">
              {fa ? "ابتدا این کارها باید تمام شوند" : "Complete these prerequisites first"}
            </p>
            {dependencies.map((dep, index) => (
              <p className="mt-1 text-muted" key={dep?.id || index}>
                {dep
                  ? fa
                    ? dep.title_fa
                    : dep.title_en
                  : fa
                    ? "وضعیت پیش‌نیاز در زمان ثبت بررسی می‌شود"
                    : "This prerequisite will be checked on save"}
              </p>
            ))}
          </div>
        )}
        {!!task.checklist.length && (
          <ul className="list-inside list-disc">
            {task.checklist.map((item, i) => (
              <li key={i}>{item}</li>
            ))}
          </ul>
        )}
        {!open && task.completed_at && (
          <p>
            {fa ? "زمان ثبت" : "Recorded"} · <Day value={task.completed_at} withTime />
          </p>
        )}
        {task.skip_reason && <p className="break-words">{task.skip_reason}</p>}
        {!!access.length && (
          <fieldset className="grid gap-2" disabled={!can.edit || !open || pending}>
            <legend className="mb-2 font-medium">{fa ? "دسترسی‌های تأییدشده" : "Verified access"}</legend>
            {access.map((item, index) => (
              <label className="flex items-center gap-2" key={item.name}>
                <input
                  type="checkbox"
                  checked={item.done}
                  onChange={() => setAccess(access.map((x, i) => (i === index ? { ...x, done: !x.done } : x)))}
                />
                <bdi>{item.name}</bdi>
              </label>
            ))}
          </fieldset>
        )}
        {open && can.edit ? (
          <>
            {can.reschedule && (
              <Field label={fa ? "سررسید" : "Due date"}>
                <DatePicker value={date} onChange={setDate} disabled={pending} />
              </Field>
            )}
            <Field label={fa ? "یادداشت پیگیری" : "Follow-up notes"}>
              <Textarea
                value={notes}
                maxLength={2000}
                rows={2}
                disabled={pending}
                onChange={(event) => setNotes(event.target.value)}
              />
            </Field>
            <div className="flex flex-wrap gap-2">
              <Button size="sm" variant="outline" disabled={pending || !changed} onClick={() => update()}>
                {fa ? "ذخیرهٔ تغییرات" : "Save changes"}
              </Button>
              <Button size="sm" disabled={pending || waiting} onClick={() => update("done")}>
                <Check size={15} aria-hidden />
                {fa ? "تأیید انجام کار" : "Confirm completion"}
              </Button>
            </div>
          </>
        ) : (
          <>
            {task.notes && <p className="whitespace-pre-wrap break-words">{task.notes}</p>}
            {!open && can.reopen && (
              <Button className="w-fit" size="sm" variant="outline" loading={pending} onClick={() => update("pending")}>
                <RotateCcw size={15} aria-hidden />
                {fa ? "بازگشایی کار" : "Reopen task"}
              </Button>
            )}
          </>
        )}
        {error && (
          <p className="text-danger" role="alert">
            {error}
          </p>
        )}
      </div>
    </details>
  );
}

/** A single task opened from the assignee notification, without loading the wider hire board. */
export function TaskFocus({ task, viewer, today }: { task: Row["task"]; viewer: TaskViewer; today: string }) {
  const [notice, setNotice] = useState("");
  const row = reviewTasks([task], today)[0];
  if (!row) return null;
  return (
    <section className="max-w-3xl">
      {notice && (
        <p role="status" className="mb-3 text-sm">
          {notice}
        </p>
      )}
      <TaskDetails key={task.version} row={row} viewer={viewer} saved={setNotice} expanded />
    </section>
  );
}

export function TaskReview({ items, viewer, hireId, today }: Props) {
  const fa = useLocale() === "fa";
  const [filter, setFilter] = useState<Queue>("all");
  const [adding, setAdding] = useState(false);
  const [notice, setNotice] = useState("");
  const rows = reviewTasks(items, today);
  const visible = rows.filter((item) => item.queues.includes(filter));
  const labels: Record<Queue, string> = fa
    ? { all: "همه", overdue: "عقب‌افتاده", today: "امروز", week: "هفتهٔ اول", waiting: "در انتظار", closed: "بسته" }
    : { all: "All", overdue: "Overdue", today: "Today", week: "Week one", waiting: "Waiting", closed: "Closed" };
  const progress = rows.filter(({ task }) => task.required);
  const complete = progress.filter(({ task }) => task.status === "done").length;
  const formatter = new Intl.NumberFormat(fa ? "fa" : "en");
  return (
    <section className="min-w-0" aria-label={fa ? "پیگیری کارها" : "Task review"}>
      <header className="flex flex-wrap items-center justify-between gap-3 py-4">
        <div>
          <SectionTitle className="font-semibold">{fa ? "پیگیری کارها" : "Task review"}</SectionTitle>
          <p className="mt-1 text-sm text-muted">
            {fa
              ? `${formatter.format(complete)} از ${formatter.format(progress.length)} کار ضروری انجام شده`
              : `${complete} of ${progress.length} required tasks complete`}
          </p>
        </div>
        {viewer.write && !viewer.closed && (viewer.hr || viewer.manager) && (
          <Button variant="outline" size="sm" aria-expanded={adding} onClick={() => setAdding(!adding)}>
            <CalendarPlus size={16} aria-hidden />
            {fa ? "پیگیری جدید" : "New follow-up"}
          </Button>
        )}
      </header>
      {adding && (
        <FollowUp
          hireId={hireId}
          today={today}
          saved={() => {
            setFilter("all");
            setAdding(false);
            setNotice(fa ? "پیگیری به کارهای شما اضافه شد" : "Follow-up added to your tasks");
          }}
        />
      )}
      <div
        className="grid grid-cols-3 gap-x-1 border-b border-line sm:flex sm:flex-wrap sm:gap-x-5"
        role="group"
        aria-label={fa ? "وضعیت کار" : "Filter tasks"}
      >
        {(Object.keys(labels) as Queue[]).map((key) => (
          <button
            key={key}
            type="button"
            onClick={() => setFilter(key)}
            aria-pressed={filter === key}
            className="flex items-center justify-center gap-1.5 border-b-2 border-transparent py-3 text-xs sm:text-sm text-muted hover:text-fg aria-pressed:border-fg aria-pressed:text-fg"
          >
            {labels[key]}{" "}
            <span className="tabular-nums">{formatter.format(rows.filter((r) => r.queues.includes(key)).length)}</span>
          </button>
        ))}
      </div>
      {filter === "week" && (
        <p className="mt-3 text-sm text-muted">
          {fa
            ? "کارهای باز با سررسید از روز شروع تا پایان روز هفتم."
            : "Open tasks due from the start date through day seven."}
        </p>
      )}
      {notice && (
        <p role="status" className="mt-2 text-sm">
          {notice}
        </p>
      )}
      <div className="divide-y divide-line">
        {visible.map((row) => (
          <TaskDetails key={row.task.id + "-" + row.task.version} row={row} viewer={viewer} saved={setNotice} />
        ))}
      </div>
      {!visible.length && (
        <p className="py-6 text-sm text-muted">{fa ? "در این بخش کاری وجود ندارد." : "No tasks match this view."}</p>
      )}
    </section>
  );
}
