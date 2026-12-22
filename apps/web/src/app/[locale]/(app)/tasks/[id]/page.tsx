import { todayIsoInTehran } from "@resana/ui/jalali";
import { PageHeader } from "@resana/ui/page-header";
import { SkeletonTable } from "@resana/ui/skeleton";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { TaskFocus } from "@/components/task-review";
import { Link } from "@/i18n/navigation";
import { api } from "@/lib/api/client";
import { load } from "@/lib/data";
import { getMe, roles } from "@/lib/session";

async function AssignedTask({ id }: { id: string }) {
  const client = await api();
  const [me, task] = await Promise.all([
    getMe(),
    load(client.GET("/v1/tasks/{task_id}", { params: { path: { task_id: id } } })),
  ]);
  if (!me) return null;
  // A task can be visible to an assignee who cannot view the personnel file.
  const hire = me.scopes.includes("pazira.new_hires:read")
    ? (
        await client.GET("/v1/new-hires/{new_hire_id}", {
          params: { path: { new_hire_id: task.new_hire_id } },
        })
      ).data
    : undefined;
  const viewer = {
    id: me.id,
    hr: roles(me).hr,
    manager: !!hire && "manager_user_id" in hire && hire.manager_user_id === me.id,
    write: me.scopes.includes("pazira.tasks:write"),
    closed: !!hire && ["withdrawn", "left", "confirmed", "not_confirmed"].includes(hire.status),
  };
  return (
    <>
      {task.new_hire && (
        <p className="text-sm text-muted">
          {hire ? (
            <Link className="underline" href={`/new-hires/${task.new_hire_id}/tasks`}>
              {task.new_hire.name_fa}
            </Link>
          ) : (
            task.new_hire.name_fa
          )}{" "}
          · {task.new_hire.position_title}
        </p>
      )}
      <TaskFocus task={task} viewer={viewer} today={todayIsoInTehran()} />
    </>
  );
}

export default async function NotificationTask({ params }: { params: Promise<{ locale: string; id: string }> }) {
  const { locale, id } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("tasks");
  return (
    <>
      <PageHeader title={t("title")} />
      <Link className="text-sm underline" href="/tasks">
        {locale === "fa" ? "همهٔ کارهای من" : "Back to my tasks"}
      </Link>
      <Suspense fallback={<SkeletonTable rows={1} />}>
        <AssignedTask id={id} />
      </Suspense>
    </>
  );
}
