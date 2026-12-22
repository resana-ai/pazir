import { Card, CardDescription, CardHeader, CardTitle } from "@resana/ui/card";
import { formatPercent, localizeDigits } from "@resana/ui/format";
import { PageHeader } from "@resana/ui/page-header";
import { SkeletonCards } from "@resana/ui/skeleton";
import { Stat } from "@resana/ui/stat";
import { ArrowLeft } from "lucide-react";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { Link } from "@/i18n/navigation";
import { api } from "@/lib/api/client";
import { load } from "@/lib/data";
import { num, reportsFor } from "@/lib/reports";
import { getMe, roles } from "@/lib/session";

type Props = { params: Promise<{ locale: string }> };

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "reports" });
  return { title: t("title") };
}

/** The headline numbers, then every report this person may open, each on its own page. */
async function Reports() {
  const t = await getTranslations("reports");
  const locale = (await getLocale()) as "fa" | "en";
  const [overview, me] = await Promise.all([
    load((await api()).GET("/v1/reports/{name}", { params: { path: { name: "overview" } } })),
    getMe(),
  ]);
  const hr = me ? roles(me).hr : false;
  const n = (value: unknown) => {
    const v = num(value);
    return v === null ? "—" : localizeDigits(v, locale);
  };
  const ready = num(overview.day_one_ready_ratio);
  return (
    <div className="grid gap-6">
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Stat label={t("startingThisWeek")} value={n(overview.starting_this_week)} />
        <Stat label={t("dayOneReady")} value={ready === null ? "—" : formatPercent(ready, locale)} />
        <Stat label={t("medianDays")} value={n(overview.median_days_to_signed_contract)} goodWhen="down" />
        <Stat label={t("withdrawn")} value={n(overview.withdrawn)} goodWhen="down" />
      </div>
      <nav aria-label={t("all")}>
        <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {reportsFor(hr).map((name) => (
            <li key={name}>
              <Card
                interactive
                className="relative h-full focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-ring"
              >
                <CardHeader className="pb-5 sm:pb-6">
                  <CardTitle className="flex items-center justify-between gap-2">
                    {/* the whole card is the link; its name is the report's title */}
                    <Link href={`/reports/${name}`} className="outline-none after:absolute after:inset-0">
                      {t(`names.${name}`)}
                    </Link>
                    <ArrowLeft aria-hidden className="size-4 text-muted ltr:rotate-180" />
                  </CardTitle>
                  <CardDescription>{t(`about.${name}`)}</CardDescription>
                </CardHeader>
              </Card>
            </li>
          ))}
        </ul>
      </nav>
    </div>
  );
}

export default async function ReportsPage({ params }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("reports");
  return (
    <>
      <PageHeader title={t("title")} description={t("description")} />
      <Suspense fallback={<SkeletonCards count={4} label={t("loading")} />}>
        <Reports />
      </Suspense>
    </>
  );
}
