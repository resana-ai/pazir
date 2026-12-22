import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { Input } from "@resana/ui/input";
import { PageHeader } from "@resana/ui/page-header";
import { NativeSelect } from "@resana/ui/select";
import { SkeletonCards } from "@resana/ui/skeleton";
import { Filter, X } from "lucide-react";
import { notFound } from "next/navigation";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { crumbLink } from "@/components/crumbs";
import { DownloadCsv } from "@/components/download-csv";
import { PageExplain } from "@/components/page-ai";
import { ReportView } from "@/components/report-views";
import { Link } from "@/i18n/navigation";
import { api } from "@/lib/api/client";
import { loadIfAllowed } from "@/lib/data";
import { isReport, type ReportName, reportFilters, reportTable } from "@/lib/reports";
import { DateInput } from "@/components/date-input";

type Query = Record<string, string | string[] | undefined>;
type Props = { params: Promise<{ locale: string; name: string }>; searchParams: Promise<Query> };

export async function generateMetadata({ params }: Props) {
  const { locale, name } = await params;
  const t = await getTranslations({ locale, namespace: "reports" });
  return { title: isReport(name) ? t(`names.${name}`) : t("title") };
}

/** One report with its filters (start dates, department, workplace) and a CSV of what is shown. */
async function Report({
  name,
  locale,
  searchParams,
}: {
  name: ReportName;
  locale: string;
  searchParams: Promise<Query>;
}) {
  const t = await getTranslations("reports");
  const errors = await getTranslations("errors");
  const filters = reportFilters(await searchParams);
  const client = await api();
  const [report, employer] = await Promise.all([
    loadIfAllowed(client.GET("/v1/reports/{name}", { params: { path: { name }, query: filters } })),
    loadIfAllowed(client.GET("/v1/settings/{section}", { params: { path: { section: "employer" } } })),
  ]);
  if (!report) return <Alert tone="info">{errors("forbidden")}</Alert>;
  const workplaces = Array.isArray(employer?.workplaces) ? (employer.workplaces as { id: string; name: string }[]) : [];
  const filtered = Object.keys(filters).length > 0;
  return (
    <div className="grid gap-6">
      <form className="flex flex-wrap items-end gap-3" aria-label={t("filters")}>
        <label className="flex flex-col gap-1.5 text-sm font-medium">
          {t("from")}
          <DateInput name="from" defaultValue={filters.from ?? ""} />
        </label>
        <label className="flex flex-col gap-1.5 text-sm font-medium">
          {t("to")}
          <DateInput name="to" defaultValue={filters.to ?? ""} />
        </label>
        <label className="flex min-w-48 flex-col gap-1.5 text-sm font-medium">
          {t("department")}
          <Input name="department" defaultValue={filters.department ?? ""} maxLength={120} />
        </label>
        {workplaces.length ? (
          <label className="flex min-w-48 flex-col gap-1.5 text-sm font-medium">
            {t("workplace")}
            <NativeSelect name="workplace_id" defaultValue={filters.workplace_id ?? ""}>
              <option value="">{t("allWorkplaces")}</option>
              {workplaces.map((workplace) => (
                <option key={workplace.id} value={workplace.id}>
                  {workplace.name}
                </option>
              ))}
            </NativeSelect>
          </label>
        ) : null}
        <Button type="submit" variant="outline">
          <Filter aria-hidden /> {t("apply")}
        </Button>
        {filtered ? (
          <Button asChild variant="ghost">
            <Link href={`/reports/${name}`}>
              <X aria-hidden />
              {t("clear")}
            </Link>
          </Button>
        ) : null}
        <div className="ms-auto">
          <DownloadCsv filename={`pazira-${name}.csv`} rows={reportTable(report)} label={t("csv")} />
        </div>
      </form>
      <PageExplain
        locale={locale}
        surface={`reports.${name}`}
        title={t(`names.${name}`)}
        instruction="Explain what this onboarding report shows and what stands out, for an HR lead."
        context={{ about: t(`about.${name}`), filters, rows: reportTable(report).slice(0, 60) }}
      />
      <ReportView name={name} data={report} />
    </div>
  );
}

export default async function ReportPage({ params, searchParams }: Props) {
  const { locale, name } = await params;
  setRequestLocale(locale);
  if (!isReport(name)) notFound();
  const t = await getTranslations("reports");
  return (
    <>
      <PageHeader
        title={t(`names.${name}`)}
        description={t(`about.${name}`)}
        renderLink={crumbLink}
        breadcrumbs={[{ label: t("title"), href: "/reports" }, { label: t(`names.${name}`) }]}
      />
      <Suspense fallback={<SkeletonCards count={3} label={t("loading")} />}>
        <Report name={name} locale={locale} searchParams={searchParams} />
      </Suspense>
    </>
  );
}
