import { CircleCheck, ClipboardList, FileWarning } from "lucide-react";
import { formatDate, localizeDigits } from "@resana/ui/format";
import { ActionButton } from "@/components/action-kit";
import { Link } from "@/i18n/navigation";
import { changePersonalTask } from "@/lib/actions";
import { api } from "@/lib/api/client";

export async function FirstDayChecklist({ lang, start }: { lang: "fa" | "en"; start: string }) {
  const fa = lang === "fa";
  const client = await api();
  const [{ data: work }, { data: files }] = await Promise.all([
    client.GET("/v1/portal/tasks"),
    client.GET("/v1/portal/documents"),
  ]);
  const tasks = (work?.items ?? []).filter((task) => task.status === "pending" || task.status === "done");
  const corrections = (files?.items ?? []).filter((doc) => doc.status === "rejected");
  const due = tasks.filter((task) => task.status === "pending" && task.due_date && task.due_date <= start);
  if (work && files && !tasks.length && !corrections.length) return null;
  return (
    <section
      aria-labelledby="first-day-title"
      className="grid min-w-0 scroll-mt-20 gap-3 rounded-xl border border-line p-4"
    >
      <h2 id="first-day-title" className="flex items-center gap-2 font-semibold">
        <ClipboardList aria-hidden size={18} />
        {fa ? "آمادگی برای روز اول" : "Ready for day one"}
      </h2>
      {!work || !files ? (
        <p role="alert" className="text-sm">
          {fa ? "فهرست کامل بارگذاری نشد. صفحه را تازه کنید." : "Some items did not load. Refresh to try again."}
        </p>
      ) : (
        <p className="text-sm text-muted" role="status">
          {fa ? "کارهای باقی‌مانده تا روز اول" : "Tasks still due by day one"} · {localizeDigits(due.length, lang)}
        </p>
      )}
      {corrections.map((doc) => (
        <Link
          key={doc.id}
          href={`/documents#document-${encodeURIComponent(doc.id)}` as "/"}
          className="grid min-w-0 gap-2 [overflow-wrap:anywhere] rounded-lg bg-surface-2 p-3 text-sm"
        >
          <strong className="flex items-center gap-2">
            <FileWarning aria-hidden size={18} />
            {fa ? "اصلاح مدرک" : "Correction needed"} · {fa ? doc.title_fa : doc.title_en}
          </strong>
          {doc.reject_reason && <span dir="auto">{doc.reject_reason}</span>}
          <span>
            {doc.sensitivity === "high"
              ? fa
                ? "بررسی توسط مسئول مجاز مدارک حساس"
                : "Reviewed by a designated sensitive document reviewer"
              : fa
                ? "بررسی توسط تیم منابع انسانی"
                : "Reviewed by People Operations"}
          </span>
          <span className="font-medium underline">{fa ? "ارسال نسخهٔ جدید" : "Upload a replacement"}</span>
        </Link>
      ))}
      {tasks.map((task) => {
        const done = task.status === "done";
        return (
          <article key={task.id} className="grid min-w-0 gap-2 border-t border-line pt-3 text-sm">
            <h3 className="font-semibold [overflow-wrap:anywhere]" dir="auto">
              {fa ? task.title_fa : task.title_en}
            </h3>
            {task.notes && (
              <p className="text-muted [overflow-wrap:anywhere]" dir="auto">
                {task.notes}
              </p>
            )}
            <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
              {task.due_date && <time dateTime={task.due_date}>{formatDate(task.due_date, lang)}</time>}
              {task.required && <span>{fa ? "ضروری" : "Required"}</span>}
              {done && (
                <span className="inline-flex items-center gap-1">
                  <CircleCheck aria-hidden size={14} />
                  {fa ? "انجام شد" : "Done"}
                </span>
              )}
            </div>
            <ActionButton
              action={changePersonalTask.bind(null, task.id, done ? "pending" : "done")}
              variant={done ? "outline" : "primary"}
              label={done ? (fa ? "بازگشایی کار" : "Reopen task") : fa ? "ثبت انجام کار" : "Mark as done"}
              success={fa ? "فهرست به‌روز شد." : "Checklist updated."}
              block
            />
          </article>
        );
      })}
    </section>
  );
}
