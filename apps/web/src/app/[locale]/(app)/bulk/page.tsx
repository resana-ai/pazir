import { UsersRound } from "lucide-react";
import { Link } from "@/i18n/navigation";
import { Button } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { EmptyState } from "@resana/ui/empty-state";
import { PageHeader } from "@resana/ui/page-header";
import { SkeletonTable } from "@resana/ui/skeleton";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { BulkPicker, type Sendable } from "@/components/bulk-forms";
import { crumbLink } from "@/components/crumbs";
import { previewBulkSend } from "@/lib/actions";
import { api } from "@/lib/api/client";
import { previewSelection } from "@/lib/bulk";
import { BRAND_ID } from "@/lib/constants";
import { load } from "@/lib/data";
import { everyPage } from "@/lib/pages";

type Props = { params: Promise<{ locale: string }>; searchParams: Promise<{ preview?: string | string[] }> };

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "bulk" });
  return { title: t("title") };
}

/** Approved contracts that can go out together, with the reason when one cannot yet. */
async function Contracts({ searchParams }: Pick<Props, "searchParams">) {
  const shell = await getTranslations("shell");
  const t = await getTranslations("bulk");
  const locale = (await getLocale()) as "fa" | "en";
  const client = await api();
  const { preview } = await searchParams;
  const batch =
    typeof preview === "string" && /^bsb_[a-zA-Z0-9_-]+$/.test(preview)
      ? await load(client.GET("/v1/contracts/bulk-send/{batch_id}", { params: { path: { batch_id: preview } } }))
      : null;
  const restored = batch ? previewSelection(batch) : undefined;
  const contracts = await everyPage((cursor) =>
    load(client.GET("/v1/contracts", { params: { query: { status: ["approved"], limit: 100, cursor } } })),
  );
  if (contracts.length === 0) {
    return (
      <Card>
        <EmptyState
          art="inbox"
          product={BRAND_ID}
          locale={locale}
          title={t("emptyTitle")}
          description={t("emptyBody")}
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
    );
  }
  const hires = await everyPage((cursor) =>
    load(client.GET("/v1/new-hires", { params: { query: { limit: 100, cursor } } })),
  );
  const people = new Map(hires.map((hire) => [hire.id, hire]));
  const rows: Sendable[] = contracts.map((contract) => {
    const hire = people.get(contract.new_hire_id);
    return {
      id: contract.id,
      name: hire?.name_fa ?? contract.new_hire_id,
      kind: contract.contract_kind,
      startDate: hire?.start_date ?? contract.term.start ?? null,
      blocked:
        !hire || hire.status === "withdrawn"
          ? t(hire ? "errors.withdrawn" : "errors.not_found")
          : contract.pdf_status !== "ready" || !contract.document_sha256
            ? t("blocked.pdf")
            : contract.needs_revalidation
              ? t("blocked.revalidate")
              : contract.validation.some((rule) => rule.severity === "error")
                ? t("errors.contract-validation-failed")
                : null,
    };
  });
  return (
    <BulkPicker key={restored ? batch?.id : "new"} preview={previewBulkSend} contracts={rows} restored={restored} />
  );
}

export default async function BulkPage({ params, searchParams }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("bulk");
  const nav = await getTranslations("shell");
  return (
    <>
      <PageHeader
        title={t("title")}
        description={t("description")}
        renderLink={crumbLink}
        breadcrumbs={[{ label: nav("newHires"), href: "/new-hires" }, { label: t("title") }]}
      />
      <Suspense fallback={<SkeletonTable rows={4} label={t("loading")} />}>
        <Contracts searchParams={searchParams} />
      </Suspense>
    </>
  );
}
