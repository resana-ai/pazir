import { Alert } from "@resana/ui/alert";
import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card, CardContent } from "@resana/ui/card";
import { EmptyState } from "@resana/ui/empty-state";
import { PageHeader } from "@resana/ui/page-header";
import { SkeletonCards } from "@resana/ui/skeleton";
import { Signature, UsersRound } from "lucide-react";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { Day } from "@/components/day";
import { ReviewQueue, reviewParams, type QueueParams } from "@/components/review-queue";
import { Link } from "@/i18n/navigation";
import { api } from "@/lib/api/client";
import { BRAND_ID } from "@/lib/constants";
import { loadIfAllowed } from "@/lib/data";
import { getMe, roles } from "@/lib/session";

type Props = { params: Promise<{ locale: string }>; searchParams: Promise<QueueParams> };

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "signatures" });
  return { title: t("title") };
}

async function Pending({ search }: { search: Promise<QueueParams> }) {
  const filters = reviewParams(await search, "signatures");
  const shell = await getTranslations("shell");
  const t = await getTranslations("signatures");
  const hire = await getTranslations("hire.contract");
  const kinds = await getTranslations("status.employment");
  const locale = (await getLocale()) as "fa" | "en";
  const me = await getMe();
  const { q, order, offset, limit } = filters;
  const pending =
    me && roles(me).signatory
      ? await loadIfAllowed(
          (await api()).GET("/v1/signatures/pending", {
            params: {
              query: { q: q || undefined, employee_signed: order ? order === "employee" : undefined, offset, limit },
            },
          }),
        )
      : null;
  if (!pending) {
    const errors = await getTranslations("errors");
    return <Alert tone="info">{errors("forbidden")}</Alert>;
  }
  return (
    <ReviewQueue filters={filters} count={pending.count}>
      {pending.items.length === 0 ? (
        <Card>
          <EmptyState
            art="document"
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
      ) : (
        <ul className="grid gap-4 lg:grid-cols-2">
          {pending.items.map((item) => (
            <li key={item.contract_id}>
              <Card>
                <CardContent className="flex flex-col gap-3 pt-6">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h2 className="min-w-0 break-words text-base font-semibold [overflow-wrap:anywhere]">
                      {item.new_hire_name}
                    </h2>
                    <Badge tone={item.employee_signed ? "success" : "warning"}>
                      {item.employee_signed ? t("employeeSigned") : t("employerFirst")}
                    </Badge>
                  </div>
                  <p className="break-words text-sm text-muted [overflow-wrap:anywhere]">
                    {item.position_title} ·{" "}
                    {kinds.has(item.contract_kind) ? kinds(item.contract_kind) : item.contract_kind}
                  </p>
                  <p className="text-sm">
                    {hire("deadline")}: <Day value={item.signing_deadline} />
                  </p>
                  <Button asChild variant="product" className="self-start">
                    <Link href={`/signatures/${item.contract_id}`}>
                      <Signature aria-hidden />
                      {t("sign")}
                    </Link>
                  </Button>
                </CardContent>
              </Card>
            </li>
          ))}
        </ul>
      )}
    </ReviewQueue>
  );
}

export default async function SignaturesPage({ params, searchParams }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("signatures");
  return (
    <>
      <PageHeader title={t("title")} description={t("description")} />
      <Suspense fallback={<SkeletonCards count={2} />}>
        <Pending search={searchParams} />
      </Suspense>
    </>
  );
}
