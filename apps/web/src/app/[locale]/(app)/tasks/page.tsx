import { UsersRound } from "lucide-react";
import { Button } from "@resana/ui/button";
import { Card, CardContent } from "@resana/ui/card";
import { EmptyState } from "@resana/ui/empty-state";
import { todayIsoInTehran } from "@resana/ui/jalali";
import { PageHeader } from "@resana/ui/page-header";
import { SkeletonTable } from "@resana/ui/skeleton";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { ActionButton } from "@/components/action-button";
import { Day } from "@/components/day";
import { PageInsight } from "@/components/page-ai";
import { StatusBadge } from "@/components/status";
import { Link } from "@/i18n/navigation";
import { completeTask } from "@/lib/actions";
import { api } from "@/lib/api/client";
import { BRAND_ID } from "@/lib/constants";
import { load } from "@/lib/data";
import { everyPage } from "@/lib/pages";

type Props = { params: Promise<{ locale: string }> };

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "tasks" });
  return { title: t("title") };
}

async function MyTasks() {
  const shell = await getTranslations("shell");
  const t = await getTranslations("tasks");
  const hire = await getTranslations("hire.tasks");
  const roles = await getTranslations("status.role");
  const locale = (await getLocale()) as "fa" | "en";
  const client = await api();
  const tasks = await everyPage((cursor) =>
    load(client.GET("/v1/tasks", { params: { query: { mine: true, status: ["pending"], limit: 100, cursor } } })),
  );
  if (tasks.length === 0) {
    return (
      <Card>
        <EmptyState
          art="inbox"
          product={BRAND_ID}
          locale={locale}
          title={t("empty")}
          compact
          actions={
            <Button asChild variant="outline">
              <Link href="/new-hires">
                <UsersRound aria-hidden /> {shell("openNewHires")}
              </Link>
            </Button>
          }
        />
      </Card>
    );
  }
  const today = todayIsoInTehran();
  return (
    <div className="grid gap-4">
      <PageInsight
        locale={locale}
        surface="my_tasks"
        task="suggest"
        title={t("title")}
        heading={locale === "fa" ? "اولویت‌بندی با هوش مصنوعی" : "AI triage: what to do first"}
        instruction="These are the person's open onboarding tasks. Say which to do first and why, using due dates and who they are for."
        context={{
          today,
          open_tasks: tasks.length,
          overdue: tasks.filter((task) => task.due_date && task.due_date < today).length,
          due_today: tasks.filter((task) => task.due_date === today).length,
          tasks: tasks.slice(0, 30).map((task) => ({
            task: locale === "en" ? task.title_en : task.title_fa,
            for: task.new_hire?.name_fa ?? null,
            due: task.due_date,
            owner: roles.has(task.owner_role) ? roles(task.owner_role) : task.owner_role,
          })),
        }}
      />
      <Card>
        <CardContent className="pt-2 max-sm:px-2">
          <Table aria-label={t("title")} className="max-sm:block">
            <THead className="max-sm:sr-only">
              <TR>
                <TH>{t("title")}</TH>
                <TH>{hire("owner")}</TH>
                <TH>{hire("due")}</TH>
                <TH>
                  <span className="sr-only">{hire("complete")}</span>
                </TH>
              </TR>
            </THead>
            <TBody className="max-sm:block">
              {tasks.map((task) => (
                <TR
                  key={task.id}
                  className="max-sm:grid max-sm:grid-cols-[minmax(0,1fr)_auto] max-sm:items-center max-sm:gap-x-2 max-sm:gap-y-1 max-sm:p-3"
                >
                  <TD className="max-sm:col-span-2 max-sm:p-0 max-sm:pb-1 max-sm:wrap-anywhere">
                    <Link href={`/tasks/${task.id}`} className="block font-medium hover:underline">
                      {locale === "en" ? task.title_en : task.title_fa}
                    </Link>
                    {task.new_hire ? (
                      <Link href={`/tasks/${task.id}`} className="text-xs text-accent hover:underline">
                        {t("for", { name: task.new_hire.name_fa })}
                      </Link>
                    ) : null}
                  </TD>
                  <TD className="max-sm:p-0 max-sm:text-xs">
                    <span className="text-muted sm:hidden">{hire("owner")} </span>
                    {roles.has(task.owner_role) ? roles(task.owner_role) : task.owner_role}
                  </TD>
                  <TD className="max-sm:col-start-1 max-sm:p-0 max-sm:text-xs">
                    <span className="text-muted sm:hidden">{hire("due")} </span>
                    <Day value={task.due_date} />
                  </TD>
                  <TD className="text-end max-sm:col-start-2 max-sm:row-span-2 max-sm:row-start-2 max-sm:p-0 max-sm:[&_button]:min-h-11">
                    {task.active ? (
                      <ActionButton
                        action={completeTask.bind(null, task.id, task.version)}
                        label={hire("complete")}
                        success={hire("completed")}
                      />
                    ) : (
                      <StatusBadge kind="task" value={task.status} />
                    )}
                  </TD>
                </TR>
              ))}
            </TBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}

export default async function TasksPage({ params }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("tasks");
  return (
    <>
      <PageHeader title={t("title")} description={t("description")} />
      <Suspense fallback={<SkeletonTable rows={5} />}>
        <MyTasks />
      </Suspense>
    </>
  );
}
