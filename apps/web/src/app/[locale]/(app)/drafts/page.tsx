import { UsersRound } from "lucide-react";
import { Link } from "@/i18n/navigation";
import { Button } from "@resana/ui/button";
import { Badge } from "@resana/ui/badge";
import { Card, CardContent } from "@resana/ui/card";
import { EmptyState } from "@resana/ui/empty-state";
import { PageHeader } from "@resana/ui/page-header";
import { SkeletonCards } from "@resana/ui/skeleton";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { ActionButton } from "@/components/action-button";
import { Day } from "@/components/day";
import { ReviewQueue, reviewParams, type QueueParams } from "@/components/review-queue";
import { confirmDraft, discardDraft } from "@/lib/actions";
import { api } from "@/lib/api/client";
import { BRAND_ID } from "@/lib/constants";
import { load } from "@/lib/data";

type Props = { params: Promise<{ locale: string }>; searchParams: Promise<QueueParams> };

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "drafts" });
  return { title: t("title") };
}

async function Drafts({ search }: { search: Promise<QueueParams> }) {
  const filters = reviewParams(await search, "drafts");
  const shell = await getTranslations("shell");
  const t = await getTranslations("drafts");
  const sources = await getTranslations("status.source");
  const hire = await getTranslations("hire");
  const locale = (await getLocale()) as "fa" | "en";
  const { q, source, focus, offset, limit } = filters;
  const drafts = await load(
    (await api()).GET("/v1/drafts", {
      params: { query: { q: q || undefined, source, focus: focus || undefined, offset, limit } },
    }),
  );
  return (
    <ReviewQueue filters={filters} count={drafts.count}>
      {drafts.items.length === 0 ? (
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
      ) : (
        <ul className="grid gap-4 lg:grid-cols-2">
          {drafts.items.map((draft) => (
            <li key={draft.id}>
              <Card>
                <CardContent className="flex flex-col gap-3 pt-6">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h2 className="min-w-0 break-words text-base font-semibold [overflow-wrap:anywhere]">
                      {draft.name_fa}
                    </h2>
                    <Badge tone="ai">
                      {t("from", { source: sources.has(draft.source) ? sources(draft.source) : draft.source })}
                    </Badge>
                  </div>
                  <p className="break-words text-sm text-muted [overflow-wrap:anywhere]">{draft.position_title}</p>
                  <p className="text-sm">
                    {hire("startDate")}: <Day value={draft.start_date} />
                  </p>
                  {draft.warnings.length ? (
                    <ul className="list-inside list-disc text-sm text-warning-fg">
                      {draft.warnings.map((w) => (
                        <li key={w.code}>{w.detail ?? w.code}</li>
                      ))}
                    </ul>
                  ) : null}
                  <div className="flex flex-wrap gap-2">
                    <ActionButton
                      action={confirmDraft.bind(null, draft.id)}
                      label={t("confirm")}
                      success={t("confirmed")}
                      variant="product"
                    />
                    <ActionButton
                      action={discardDraft.bind(null, draft.id)}
                      label={t("discard")}
                      success={t("discarded")}
                      variant="danger-ghost"
                    />
                  </div>
                </CardContent>
              </Card>
            </li>
          ))}
        </ul>
      )}
    </ReviewQueue>
  );
}

export default async function DraftsPage({ params, searchParams }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("drafts");
  return (
    <>
      <PageHeader title={t("title")} description={t("description")} />
      <Suspense fallback={<SkeletonCards count={2} />}>
        <Drafts search={searchParams} />
      </Suspense>
    </>
  );
}
