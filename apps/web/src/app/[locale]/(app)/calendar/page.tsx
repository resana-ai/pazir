import { Button } from "@resana/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { todayIsoInTehran } from "@resana/ui/jalali";
import { PageHeader } from "@resana/ui/page-header";
import { SkeletonCards } from "@resana/ui/skeleton";
import { CalendarClock, CalendarPlus } from "lucide-react";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { Agenda, KindFilter, MonthGrid, MonthNav } from "@/components/team-calendar";
import { api } from "@/lib/api/client";
import { CALENDAR_KINDS, monthCounts, monthKey, monthView, parseKinds, parseMonth } from "@/lib/calendar";
import { load } from "@/lib/data";

type Search = { month?: string; kinds?: string };
type Props = { params: Promise<{ locale: string }>; searchParams: Promise<Search> };

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "calendar" });
  return { title: t("title") };
}

async function Month({ searchParams }: { searchParams: Promise<Search> }) {
  // The month and the filter come with the request, so this part streams in under the header.
  const search = await searchParams;
  const t = await getTranslations("calendar");
  const kinds = parseKinds(search.kinds);
  // The session cookie is read before the clock: "today" belongs to the request, not to a prerender.
  const client = await api();
  const today = todayIsoInTehran();
  const view = monthView(parseMonth(search.month, today));
  // Always the whole window: the API answers with the kinds this person's token may read, and the
  // filter then only chooses among those.
  const all = await load(client.GET("/v1/calendar", { params: { query: { from: view.from, to: view.to } } }));
  const data = { ...all, events: all.events.filter((event) => kinds.includes(event.kind)) };
  const download = new URLSearchParams({ from: view.first, to: view.last });
  if (kinds.length < CALENDAR_KINDS.length) download.set("kinds", kinds.join(","));
  return (
    <div className="grid gap-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <MonthNav view={view} kinds={kinds} thisMonth={monthKey(parseMonth(undefined, today))} />
        <Button asChild variant="outline" size="sm">
          <a href={`/api/calendar?${download.toString()}`} download>
            <CalendarPlus aria-hidden /> {t("download")}
          </a>
        </Button>
      </div>
      <KindFilter month={view.key} kinds={kinds} available={all.kinds} counts={monthCounts(all.events, view)} />
      <MonthGrid view={view} data={data} />
      <Card>
        <CardHeader>
          <CardTitle icon={<CalendarClock aria-hidden />}>{t("agenda")}</CardTitle>
        </CardHeader>
        <CardContent className="pt-0">
          <Agenda view={view} data={data} />
        </CardContent>
      </Card>
    </div>
  );
}

export default async function CalendarPage({ params, searchParams }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("calendar");
  return (
    <>
      <PageHeader title={t("title")} description={t("description")} />
      <Suspense fallback={<SkeletonCards count={3} label={t("loading")} />}>
        <Month searchParams={searchParams} />
      </Suspense>
    </>
  );
}
