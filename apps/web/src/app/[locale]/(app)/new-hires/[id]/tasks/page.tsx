import { CalendarClock, CalendarPlus, Send } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { todayIsoInTehran } from "@resana/ui/jalali";
import { getLocale } from "next-intl/server";
import { ActionButton, ConfirmButton } from "@/components/action-button";
import { Day } from "@/components/day";
import { TaskReview } from "@/components/task-review";
import { planFirstDay, publishAgenda } from "@/lib/actions";
import { api } from "@/lib/api/client";
import { getMe, roles, type Me } from "@/lib/session";
import type { components } from "@/lib/api/schema";
import { load, loadIfAllowed } from "@/lib/data";

type Props = { params: Promise<{ locale: string; id: string }> };

async function Agenda({
  id,
  fa,
  me,
  hire,
}: {
  id: string;
  fa: boolean;
  me: Me | null;
  hire: components["schemas"]["NewHireOut"] | components["schemas"]["BuddyView"] | null;
}) {
  const client = await api();
  const params = { path: { new_hire_id: id } };
  const agenda = await loadIfAllowed(client.GET("/v1/new-hires/{new_hire_id}/agenda", { params }));
  if (!me || !agenda || !hire) return null;
  const canEdit =
    me.scopes.includes("pazira.tasks:write") &&
    (roles(me).hr || ("manager_user_id" in hire && hire.manager_user_id === me.id)) &&
    (!("status" in hire) || !["withdrawn", "left", "confirmed", "not_confirmed"].includes(hire.status));
  if (!canEdit && !agenda.items.length) return null;
  return (
    <Card>
      <CardHeader className="work-toolbar">
        <CardTitle className="flex items-center gap-2">
          <CalendarClock aria-hidden /> {fa ? "برنامهٔ هفتهٔ اول" : "First-week agenda"}
        </CardTitle>
        {canEdit && !agenda.items.length ? (
          <ActionButton
            action={planFirstDay.bind(null, id)}
            icon={<CalendarPlus aria-hidden />}
            label={fa ? "افزودن برنامهٔ روز اول" : "Plan the first day"}
            success={fa ? "برنامهٔ روز اول آماده شد" : "First day planned"}
          />
        ) : null}
        {canEdit && agenda.items.some((item) => !item.published_at) ? (
          <ConfirmButton
            action={publishAgenda.bind(null, id)}
            icon={<Send aria-hidden />}
            label={fa ? "انتشار برنامه" : "Publish agenda"}
            title={fa ? "برنامه و دعوت‌ها فرستاده شوند؟" : "Publish the plan and send invitations?"}
            description={
              fa
                ? "برنامه در پرتال نیروی جدید نمایش داده می‌شود و برای همکاران دعوت‌نامه می‌فرستیم."
                : "The new hire will see this plan in the portal. Everyone included will receive a calendar invitation."
            }
            success={fa ? "برنامه منتشر شد" : "Agenda published"}
          />
        ) : null}
      </CardHeader>
      <CardContent>
        {!agenda.items.length ? (
          <p className="text-sm text-muted">
            {fa
              ? "زمان ورود، دیدار با تیم و ناهار را پیش از انتشار بررسی کنید."
              : "Prepare arrival, team introductions and lunch. Review the schedule before publishing."}
          </p>
        ) : (
          <ol className="divide-y divide-line">
            {agenda.items.map((item) => (
              <li key={item.id} className="flex flex-wrap items-center justify-between gap-2 py-3">
                <div>
                  <strong>{item.title}</strong>
                  <p className="text-sm text-muted">
                    <Day value={item.starts_at} withTime />
                    {item.ends_at ? (
                      <>
                        {" "}
                        – <Day value={item.ends_at} withTime />
                      </>
                    ) : null}
                    {item.place ? <> · {item.place}</> : null}
                  </p>
                </div>
                {canEdit ? (
                  <details className="text-sm">
                    <summary className="cursor-pointer text-accent">{fa ? "اتصال به وقت" : "Link to Vaght"}</summary>
                    <p className="max-w-sm text-muted">
                      {fa
                        ? "در لینک رزرو وقت، شناسهٔ زیر را در external_ref وارد کنید."
                        : "Use this external_ref when creating the scheduling link in Vaght."}
                    </p>
                    <code dir="ltr" className="block select-all break-all">
                      pazira:{item.id}
                    </code>
                  </details>
                ) : null}
              </li>
            ))}
          </ol>
        )}
      </CardContent>
    </Card>
  );
}

export default async function TasksTab({ params }: Props) {
  const { id } = await params;
  const locale = await getLocale();
  const client = await api();
  const [me, hire] = await Promise.all([
    getMe(),
    loadIfAllowed(client.GET("/v1/new-hires/{new_hire_id}", { params: { path: { new_hire_id: id } } })),
  ]);
  if (!me) return null;
  const items: components["schemas"]["TaskOut"][] = [];
  let cursor: string | undefined;
  do {
    const page = await load(client.GET("/v1/tasks", { params: { query: { new_hire_id: id, limit: 100, cursor } } }));
    items.push(...page.items);
    cursor = page.next_cursor ?? undefined;
  } while (cursor);
  const viewer = {
    id: me.id,
    hr: roles(me).hr,
    manager: !!hire && "manager_user_id" in hire && hire.manager_user_id === me.id,
    write: me.scopes.includes("pazira.tasks:write"),
    closed: !!hire && ["withdrawn", "left", "confirmed", "not_confirmed"].includes(hire.status),
  };
  return (
    <div className="work-stack">
      <TaskReview items={items} hireId={id} viewer={viewer} today={todayIsoInTehran()} />
      <Agenda id={id} fa={locale === "fa"} me={me} hire={hire} />
    </div>
  );
}
