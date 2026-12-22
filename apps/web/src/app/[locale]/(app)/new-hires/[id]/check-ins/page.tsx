import { AiTag } from "@resana/ui/ai";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { formatDate } from "@resana/ui/format";
import { getLocale, getTranslations } from "next-intl/server";
import { ActionButton } from "@/components/action-button";
import { PageSort } from "@/components/page-ai";
import { StatusBadge } from "@/components/status";
import { remindCheckin } from "@/lib/actions";
import { api } from "@/lib/api/client";
import { load } from "@/lib/data";

type Props = { params: Promise<{ locale: string; id: string }> };

export default async function CheckinsTab({ params }: Props) {
  const { id } = await params;
  const t = await getTranslations("hire.checkins");
  const milestones = await getTranslations("status.milestone");
  const respondents = await getTranslations("status.respondent");
  const locale = (await getLocale()) as "fa" | "en";
  const page = await load(
    (await api()).GET("/v1/new-hires/{new_hire_id}/check-ins", { params: { path: { new_hire_id: id } } }),
  );
  if (page.items.length === 0) return <p className="text-sm text-muted">{t("empty")}</p>;
  const said = page.items
    .map((checkin) => ({
      id: checkin.id,
      text: [
        ...Object.entries(checkin.answers).map(([key, value]) => `${key}: ${String(value)}`),
        ...Object.values(checkin.free_text ?? {}).map(String),
      ]
        .join("\n")
        .trim(),
    }))
    .filter((item) => item.text);
  const fa = locale === "fa";
  return (
    <PageSort
      locale={locale}
      surface="checkins"
      items={said}
      instruction="Each item is what a new hire or their manager answered in an onboarding check-in. Judge how the onboarding is going for that person."
      options={[
        {
          value: "doing_well",
          title: fa ? "خوب پیش می‌رود" : "Doing well",
          description: "Positive answers and no open problem",
          tone: "good",
        },
        {
          value: "mixed",
          title: fa ? "نیاز به پیگیری" : "Worth a follow-up",
          description: "Mostly fine, with one thing that needs a follow-up",
          tone: "warn",
        },
        {
          value: "needs_attention",
          title: fa ? "نیازمند توجه" : "Needs attention",
          description: "A blocker, a low score or a sign that the person may leave",
          tone: "risk",
        },
      ]}
    >
      <div className="grid gap-4 md:grid-cols-2">
        {page.items.map((checkin) => (
          <Card key={checkin.id}>
            <CardHeader className="flex-row flex-wrap items-center justify-between gap-2">
              <CardTitle className="text-base">
                {milestones.has(checkin.milestone) ? milestones(checkin.milestone) : checkin.milestone} ·{" "}
                {respondents.has(checkin.respondent) ? respondents(checkin.respondent) : checkin.respondent}
              </CardTitle>
              <span className="flex flex-wrap items-center gap-2">
                <AiTag id={checkin.id} />
                <StatusBadge kind="checkin" value={checkin.status} />
              </span>
            </CardHeader>
            <CardContent className="grid gap-3 text-sm">
              {checkin.status === "open" ? (
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-muted">{t("opens", { date: formatDate(checkin.closes_on, locale) })}</span>
                  <ActionButton
                    action={remindCheckin.bind(null, checkin.id)}
                    label={t("remind")}
                    success={t("reminded")}
                  />
                </div>
              ) : null}
              {Object.keys(checkin.answers).length ? (
                <dl className="grid gap-3">
                  {Object.entries(checkin.answers).map(([key, value]) => (
                    <div key={key}>
                      <dt className="text-muted">{key}</dt>
                      <dd className="mt-0.5">{String(value)}</dd>
                    </div>
                  ))}
                </dl>
              ) : null}
              {checkin.free_text
                ? Object.values(checkin.free_text).map((text, index) => (
                    <blockquote key={index} className="rounded-control bg-surface-2 p-3 text-sm">
                      {String(text)}
                    </blockquote>
                  ))
                : null}
            </CardContent>
          </Card>
        ))}
      </div>
    </PageSort>
  );
}
