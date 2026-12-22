import { connection } from "next/server";
import { CopilotWorkflows } from "@/components/copilot-workflows";
import { workflowsUrl } from "@/lib/copilot";
import { DailyActions } from "@/components/daily-actions";
import { ProductScene } from "@/components/product-scene";
import { Button } from "@resana/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { EmptyState } from "@resana/ui/empty-state";
import { localizeDigits } from "@resana/ui/format";
import { PageHeader } from "@resana/ui/page-header";
import { SkeletonCards } from "@resana/ui/skeleton";
import { Stat } from "@resana/ui/stat";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import { todayIsoInTehran } from "@resana/ui/jalali";
import {
  Plus,
  UsersRound,
  TriangleAlert,
  CalendarDays,
  Signature,
  ClipboardCheck,
  Inbox,
  Timer,
  ChevronLeft,
  ChevronRight,
} from "lucide-react";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { BriefingSkeleton, CopilotInsights } from "@/components/copilot-insights";
import { Day } from "@/components/day";
import { StatusBadge } from "@/components/status";
import { WeekAhead } from "@/components/team-calendar";
import { Link } from "@/i18n/navigation";
import { api } from "@/lib/api/client";
import { BRAND_ID } from "@/lib/constants";
import { load } from "@/lib/data";
import { everyPage } from "@/lib/pages";
import { queueCounts } from "@/lib/queues";
import { getMe, roles } from "@/lib/session";

type Props = { params: Promise<{ locale: string }> };

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "dashboard" });
  return { title: t("title") };
}

function plusDays(iso: string, days: number): string {
  const date = new Date(`${iso}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

type Search = Promise<{ week?: string; risk?: string }>;

async function Overview({ search }: { search: Search }) {
  await connection();
  const t = await getTranslations("dashboard");
  const calendarText = await getTranslations("calendar");
  const locale = (await getLocale()) as "fa" | "en";
  const n = (value?: number) => localizeDigits(value ?? 0, locale);
  const client = await api();
  const today = todayIsoInTehran();
  const me = await getMe();
  const { hr, signatory } = me ? roles(me) : { hr: false, signatory: false };
  const { week: requested, risk } = await search;
  const offset = requested === "1" ? 1 : requested === "-1" ? -1 : 0;
  const onlyRisk = risk === "1";
  const week = Array.from({ length: 7 }, (_, index) => plusDays(today, index + offset * 7));
  const fa = locale === "fa";
  const pick = (weekOffset: number, riskyOnly = onlyRisk) =>
    ({ pathname: "/dashboard", query: { week: String(weekOffset), risk: riskyOnly ? "1" : "0" } }) as const;
  const [soon, counts, all, calendar] = await Promise.all([
    everyPage((cursor) =>
      load(
        client.GET("/v1/new-hires", {
          params: { query: { start_from: today, start_to: plusDays(today, 14), limit: 100, cursor } },
        }),
      ),
    ),
    queueCounts(hr, signatory),
    load(client.GET("/v1/new-hires", { params: { query: { limit: 1, include_closed: true } } })),
    load(client.GET("/v1/calendar", { params: { query: { from: week[0] ?? today, to: week[6] ?? today } } })),
  ]);
  if (all.items.length === 0) {
    return (
      <Card>
        <EmptyState
          art="inbox"
          product={BRAND_ID}
          locale={locale}
          title={t("emptyTitle")}
          description={t("emptyBody")}
          actions={
            <Button asChild>
              <Link href="/new-hires/new">
                <Plus aria-hidden /> {t("add")}
              </Link>
            </Button>
          }
        />
      </Card>
    );
  }
  const upcoming = soon.filter((h) => !h.needs_review && h.status !== "withdrawn");
  const risky = upcoming.filter((h) => h.readiness !== "ready");
  const shown = onlyRisk ? risky : upcoming;
  const gapTitle = await getTranslations("status.gap");
  const readyLabel = await getTranslations("status.readiness");
  const stageLabel = await getTranslations("status.newHire");
  const prep = (code: string, label: string, destination: "contract" | "tasks" | "documents", gapCodes: string[]) => ({
    code,
    label,
    action: fa ? "پیگیری" : "Review",
    dateLabel: fa ? "شروع کار" : "Starts",
    placeholder: fa ? "نام نیرو، شغل، واحد یا مورد باقی‌مانده" : "Find a hire, role, department or gap",
    partial: false,
    items: [...shown]
      .sort((a, b) => a.start_date.localeCompare(b.start_date))
      .flatMap((hire) => {
        const gaps = hire.readiness_gaps.filter((gap) => gapCodes.includes(String(gap.code)));
        if (!gaps.length) return [];
        return [
          {
            href: "/new-hires/" + hire.id + "/" + destination,
            title: hire.name_fa,
            detail: gaps
              .map((gap) => {
                const key = String(gap.code);
                return gapTitle.has(key) ? gapTitle(key, { count: Number(gap.count ?? 0) }) : label;
              })
              .join(fa ? "، " : ", "),
            date: hire.start_date,
            searchTerms: [hire.position_title],
            criteria: {
              [fa ? "آمادگی" : "Readiness"]: [readyLabel(hire.readiness)],
              [fa ? "مرحله" : "Stage"]: [stageLabel(hire.status)],
              [fa ? "واحد" : "Department"]: [hire.department || (fa ? "نامشخص" : "Unassigned")],
              [fa ? "همراه" : "Buddy"]: [
                hire.buddy_user_id ? (fa ? "تعیین‌شده" : "Assigned") : fa ? "نیازمند تعیین" : "Missing",
              ],
            },
          },
        ];
      }),
  });
  const preparation = [
    prep("first_week", fa ? "برنامهٔ منتشرنشده" : "Unpublished agenda", "tasks", ["first_week_not_published"]),
    prep("contracts", fa ? "امضای قرارداد" : "Contracts", "contract", ["contract_not_signed"]),
    prep("documents", fa ? "مدارک" : "Documents", "documents", [
      "documents_missing",
      "documents_rejected",
      "documents_pending_review",
    ]),
    prep("tasks", fa ? "کارهای باز" : "Open tasks", "tasks", ["tasks_overdue", "tasks_open_before_start"]),
  ];
  return (
    <div className="work-stack">
      <section className="work-metrics work-links">
        <Link href={pick(offset, false)} scroll={false} aria-current={!onlyRisk ? "true" : undefined}>
          <Stat label={t("startingSoon")} icon={<UsersRound />} value={n(upcoming.length)} />
        </Link>
        <Link href={pick(offset, true)} scroll={false} aria-current={onlyRisk ? "true" : undefined}>
          <Stat label={t("atRisk")} icon={<TriangleAlert />} value={n(risky.length)} />
        </Link>
        {signatory ? (
          <Link href="/signatures">
            <Stat label={t("waitingSignatures")} icon={<Signature />} value={n(counts.signatures)} />
          </Link>
        ) : null}
        {hr ? (
          <Link href="/drafts">
            <Stat label={t("draftsWaiting")} icon={<Inbox />} value={n(counts.drafts)} />
          </Link>
        ) : null}
        <Link href="/tasks">
          <Stat label={t("myTasks")} icon={<ClipboardCheck />} value={n(counts.tasks)} />
        </Link>
        <Link href="/probation">
          <Stat label={t("probationDue")} icon={<Timer />} value={n(counts.probation)} />
        </Link>
      </section>
      {hr && <DailyActions heading={fa ? "آماده‌سازی هفتهٔ اول" : "First-week preparation"} groups={preparation} />}
      <Card>
        <CardHeader className="work-toolbar">
          <CardTitle>
            <Link href="/calendar">
              <CalendarDays aria-hidden /> {calendarText("open")}
            </Link>
          </CardTitle>
          <nav className="work-period" aria-label={calendarText("weekAhead")}>
            <Link href={pick(-1)} scroll={false} aria-current={offset === -1 ? "true" : undefined}>
              <ChevronLeft className="rtl:rotate-180" /> {fa ? "هفتهٔ قبل" : "Previous"}
            </Link>
            <Link href={pick(0)} scroll={false} aria-current={offset === 0 ? "true" : undefined}>
              {fa ? "از امروز" : "Today"}
            </Link>
            <Link href={pick(1)} scroll={false} aria-current={offset === 1 ? "true" : undefined}>
              {fa ? "هفتهٔ بعد" : "Next"} <ChevronRight className="rtl:rotate-180" />
            </Link>
          </nav>
        </CardHeader>
        <CardContent>
          <WeekAhead days={week} data={calendar} />
        </CardContent>
      </Card>
      <Card>
        <CardHeader className="flex-row items-center justify-between">
          <CardTitle>{onlyRisk ? t("atRisk") : t("upcoming")}</CardTitle>
          <Button asChild variant="link">
            <Link href="/new-hires">{t("seeAll")}</Link>
          </Button>
        </CardHeader>
        <CardContent>
          {shown.length === 0 ? (
            <p className="text-sm text-muted">
              {onlyRisk
                ? fa
                  ? "در دو هفتهٔ آینده موردی برای پیگیری نیست."
                  : "No upcoming hires need attention in the next two weeks."
                : t("upcomingEmpty")}
            </p>
          ) : (
            <Upcoming hires={shown} />
          )}
        </CardContent>
      </Card>
    </div>
  );
}

async function Upcoming({
  hires,
}: {
  hires: {
    id: string;
    name_fa: string;
    position_title: string;
    start_date: string;
    readiness: string;
    status: string;
  }[];
}) {
  const t = await getTranslations("hire");
  const tabs = await getTranslations("newHires");
  return (
    <Table>
      <THead>
        <TR>
          <TH>{tabs("title")}</TH>
          <TH>{t("startDate")}</TH>
          <TH>{t("readiness")}</TH>
          <TH>{t("facts")}</TH>
        </TR>
      </THead>
      <TBody>
        {[...hires]
          .sort((a, b) => a.start_date.localeCompare(b.start_date))
          .map((hire) => (
            <TR key={hire.id}>
              <TD>
                <Link href={`/new-hires/${hire.id}`} className="font-medium text-accent hover:underline">
                  {hire.name_fa}
                </Link>
                <p className="text-xs text-muted">{hire.position_title}</p>
              </TD>
              <TD>
                <Day value={hire.start_date} />
              </TD>
              <TD>
                <StatusBadge kind="readiness" value={hire.readiness} />
              </TD>
              <TD>
                <StatusBadge kind="newHire" value={hire.status} />
              </TD>
            </TR>
          ))}
      </TBody>
    </Table>
  );
}

async function AgentReview({ locale }: { locale: string }) {
  // Read the runtime Core address after the prerender boundary.
  await connection();
  const endpoint = workflowsUrl();
  if (!endpoint) return null;
  const me = await getMe();
  if (!me?.org_id || !me.orgs.some((org) => org.id === me.org_id) || !roles(me).hr) return null;
  const client = await api();
  const templates = await client.GET("/v1/onboarding-templates").catch(() => null);
  const options = (templates?.data?.items ?? []).map(({ id, name }) => ({ value: id, name }));
  return <CopilotWorkflows key={me.org_id} endpoint={endpoint} org={me.org_id} locale={locale} options={options} />;
}

export default async function DashboardPage({ params, searchParams }: Props & { searchParams: Search }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("dashboard");
  return (
    <>
      <section className="workspace-intro">
        <div>
          <PageHeader
            title={locale === "fa" ? "آمادگی شروع به کار" : "Onboarding readiness"}
            description={t("description")}
            actions={
              <Button asChild>
                <Link href="/new-hires/new">
                  <Plus aria-hidden /> {t("add")}
                </Link>
              </Button>
            }
          />
        </div>
        <ProductScene />
      </section>
      <Suspense fallback={<BriefingSkeleton />}>
        <CopilotInsights product="pazira" locale={locale} />
      </Suspense>
      <Suspense fallback={null}>
        <AgentReview locale={locale} />
      </Suspense>
      <Suspense fallback={<SkeletonCards count={3} label={t("loading")} />}>
        <Overview search={searchParams} />
      </Suspense>
    </>
  );
}
