import { Alert } from "@resana/ui/alert";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { formatDateTime } from "@resana/ui/format";
import { Timeline } from "@resana/ui/timeline";
import { CheckCircle2, Eye, History, ListChecks } from "lucide-react";
import { getLocale, getTranslations } from "next-intl/server";
import { StartReview } from "@/components/start-review";
import { getMe, roles } from "@/lib/session";
import { Day } from "@/components/day";
import { PageInsight } from "@/components/page-ai";
import { api } from "@/lib/api/client";
import { load } from "@/lib/data";
import { memberName } from "@/lib/members";

type Props = { params: Promise<{ locale: string; id: string }> };

export default async function HireOverview({ params }: Props) {
  const { id } = await params;
  const t = await getTranslations("hire");
  const gaps = await getTranslations("status.gap");
  const sources = await getTranslations("status.source");
  const kinds = await getTranslations("status.employment");
  const locale = (await getLocale()) as "fa" | "en";
  const client = await api();
  const path = { params: { path: { new_hire_id: id } } };
  const [hire, readiness, timeline, people] = await Promise.all([
    load(client.GET("/v1/new-hires/{new_hire_id}", path)),
    load(client.GET("/v1/new-hires/{new_hire_id}/readiness", path)),
    load(client.GET("/v1/new-hires/{new_hire_id}/timeline", path)),
    client.GET("/v1/members"),
  ]);
  const me = await getMe();
  const members = people.data?.items ?? [];
  const full = "readiness" in hire ? hire : null;
  const facts: [string, React.ReactNode][] = full
    ? [
        [t("startDate"), <Day key="s" value={full.start_date} />],
        [t("department"), full.department ?? "—"],
        [t("employment"), kinds.has(full.employment_kind) ? kinds(full.employment_kind) : full.employment_kind],
        [t("manager"), memberName(members, full.manager_user_id) ?? "—"],
        [t("buddy"), memberName(members, full.buddy_user_id) ?? "—"],
        [
          t("mobile"),
          <span key="m" className="num-latin" dir="ltr">
            {full.mobile_masked ?? "—"}
          </span>,
        ],
        [t("source"), sources.has(full.source) ? sources(full.source) : full.source],
        [t("probationEnd"), <Day key="p" value={full.probation_end_date} />],
      ]
    : [];
  return (
    <div className="grid gap-6 lg:grid-cols-[3fr_2fr]">
      <div className="grid gap-6">
        <PageInsight
          locale={locale}
          surface="new_hire"
          task="suggest"
          title={`${hire.name_fa} · ${hire.position_title}`}
          heading={locale === "fa" ? "برداشت هوش مصنوعی از آمادگی روز اول" : "AI read: ready for day one?"}
          instruction="Say whether this person will be ready on their first day and what should happen next, in order."
          context={{
            status: full?.status ?? null,
            readiness: full?.readiness ?? null,
            start_date: full?.start_date ?? null,
            probation_end_date: full?.probation_end_date ?? null,
            department: full?.department ?? null,
            has_manager: Boolean(full?.manager_user_id),
            has_buddy: Boolean(full?.buddy_user_id),
            still_missing: readiness.gaps.map((gap) => {
              const code = String(gap.code);
              const count = Number(gap.count ?? 0);
              return gaps.has(code) ? gaps(code, { count }) : code;
            }),
            recent_history: timeline.items.slice(-6).map((item) => ({
              what: t.has(`event.${item.kind}`) ? t(`event.${item.kind}`) : item.kind,
              at: item.at,
            })),
          }}
        />
        {full &&
          me &&
          roles(me).hr &&
          ["draft", "invited", "offer_accepted", "contract_signed", "preboarding"].includes(full.status) && (
            <StartReview id={id} current={full.start_date} />
          )}
        <Card>
          <CardHeader>
            <CardTitle icon={<ListChecks aria-hidden />}>{t("readiness")}</CardTitle>
          </CardHeader>
          <CardContent>
            {readiness.gaps.length === 0 ? (
              <Alert tone="success" title={t("readyAll")}>
                <CheckCircle2 aria-hidden className="hidden" />
              </Alert>
            ) : (
              <>
                <p className="mb-3 text-sm text-muted">{t("gaps")}</p>
                <ul className="grid gap-2">
                  {readiness.gaps.map((gap) => {
                    const code = String(gap.code);
                    const count = Number(gap.count ?? 0);
                    return (
                      <li key={code}>
                        <Alert tone={code === "contract_not_signed" ? "danger" : "warning"}>
                          {gaps.has(code) ? gaps(code, { count }) : code}
                        </Alert>
                      </li>
                    );
                  })}
                </ul>
              </>
            )}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle icon={<History aria-hidden />}>{t("timeline")}</CardTitle>
          </CardHeader>
          <CardContent>
            {timeline.items.length === 0 ? (
              <p className="text-sm text-muted">{t("timelineEmpty")}</p>
            ) : (
              <Timeline
                items={[...timeline.items].reverse().map((item, index) => ({
                  id: `${item.kind}-${index}`,
                  title: t.has(`event.${item.kind}`) ? t(`event.${item.kind}`) : item.kind,
                  description: typeof item.title === "string" ? item.title : undefined,
                  time: formatDateTime(item.at, locale),
                  datetime: item.at,
                  tone: item.kind.includes("signed") || item.kind.endsWith("completed") ? "success" : "product",
                }))}
              />
            )}
          </CardContent>
        </Card>
      </div>
      <Card>
        <CardHeader>
          <CardTitle icon={<Eye aria-hidden />}>{t("facts")}</CardTitle>
        </CardHeader>
        <CardContent>
          <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-3 text-sm">
            {facts.map(([label, value]) => (
              <div key={label} className="contents">
                <dt className="text-muted">{label}</dt>
                <dd className="font-medium">{value}</dd>
              </div>
            ))}
          </dl>
        </CardContent>
      </Card>
    </div>
  );
}
