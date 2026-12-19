import { FirstDayChecklist } from "@/components/first-day-checklist";
import { Badge, type BadgeTone } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card, CardContent } from "@resana/ui/card";
import { formatDate, localizeDigits } from "@resana/ui/format";
import { ProgressRing } from "@resana/ui/progress";
import { ChevronLeft, Mail, Sparkles } from "lucide-react";
import { getLocale, getTranslations } from "next-intl/server";
import { Link } from "@/i18n/navigation";
import { api } from "@/lib/api/client";
import { STEP_PATHS, requireMe } from "@/lib/steps";

type Props = { params: Promise<{ locale: string }> };

const TONE: Record<string, BadgeTone> = {
  done: "success",
  action: "warning",
  todo: "info",
  waiting: "neutral",
  closed: "neutral",
};

export default async function PortalHome({ params }: Props) {
  const { locale } = await params;
  const me = await requireMe(locale);
  const t = await getTranslations("home");
  const lang = (await getLocale()) as "fa" | "en";
  const client = await api();
  const [{ data: checkins }, { data: letters }] = await Promise.all([
    client.GET("/v1/portal/check-ins"),
    client.GET("/v1/portal/letters"),
  ]);
  const open = (checkins?.items ?? []).find((c) => c.status === "open");
  const letterCount = letters?.items?.length ?? 0;
  const href = (key: string) => (key === "check_ins" && open ? `/check-ins/${open.id}` : (STEP_PATHS[key] ?? "/"));
  const next = me.steps.find((s) => s.key === me.next_step);
  return (
    <div className="grid gap-5">
      <section className="flex items-center gap-4">
        <ProgressRing value={me.progress} label={t("progress", { value: localizeDigits(me.progress, lang) })} />
        <div className="grid gap-1">
          <h1 className="text-xl font-bold">{t("hello", { name: me.name_fa })}</h1>
          <p className="text-sm text-muted">{t("start", { date: formatDate(me.start_date, lang, "long") })}</p>
        </div>
      </section>
      <p className="text-sm leading-7">
        {me.welcome ?? t("intro", { company: me.company, position: me.position_title })}
      </p>
      {next ? (
        <Button asChild block size="lg">
          <Link href={href(next.key) as "/"}>
            {t("next")}: {t(`steps.${next.key}`)}
            <ChevronLeft aria-hidden className="ltr:rotate-180" />
          </Link>
        </Button>
      ) : null}
      <FirstDayChecklist lang={lang} start={me.start_date} />
      <ol className="grid gap-2">
        {me.steps.map((step, index) => (
          <li key={step.key}>
            <Card className="relative" interactive={step.status !== "waiting" && step.status !== "closed"}>
              <CardContent className="flex items-center gap-3 py-3">
                <span className="grid size-8 shrink-0 place-items-center rounded-full bg-surface-2 text-sm font-bold">
                  {localizeDigits(index + 1, lang)}
                </span>
                {step.status === "waiting" || step.status === "closed" ? (
                  <span className="flex-1 text-sm font-medium text-muted">{t(`steps.${step.key}`)}</span>
                ) : (
                  <Link
                    href={href(step.key) as "/"}
                    className="flex-1 text-sm font-medium after:absolute after:inset-0"
                  >
                    {t(`steps.${step.key}`)}
                  </Link>
                )}
                <Badge tone={TONE[step.status] ?? "neutral"}>
                  {t.has(`status.${step.status}`) ? t(`status.${step.status}`) : step.status}
                </Badge>
              </CardContent>
            </Card>
          </li>
        ))}
      </ol>
      <Card className="relative" interactive>
        <CardContent className="flex items-center gap-3 py-3">
          <span className="grid size-8 shrink-0 place-items-center rounded-full bg-ai-soft text-ai-fg">
            <Sparkles aria-hidden className="size-4" />
          </span>
          <Link href={"/ask" as "/"} className="grid flex-1 gap-0.5 after:absolute after:inset-0">
            <span className="text-sm font-medium">{t("ask")}</span>
            <span className="text-xs text-muted">{t("askHint")}</span>
          </Link>
        </CardContent>
      </Card>
      {letterCount > 0 ? (
        <Button asChild variant="outline" block>
          <Link href={"/letters" as "/"}>
            <Mail aria-hidden />
            {t("letters", { count: localizeDigits(letterCount, lang) })}
          </Link>
        </Button>
      ) : null}
      {me.hr_contact ? <p className="text-center text-xs text-muted">{t("hr", { contact: me.hr_contact })}</p> : null}
    </div>
  );
}
