import { Badge } from "@resana/ui/badge";
import { Alert } from "@resana/ui/alert";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { PageHeader } from "@resana/ui/page-header";
import { SkeletonCards } from "@resana/ui/skeleton";
import { BookOpen } from "lucide-react";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { crumbLink } from "@/components/crumbs";
import { SignPanel } from "@/components/sign-panel";
import { StatusBadge } from "@/components/status";
import { countersign, countersignChallenge } from "@/lib/actions";
import { api } from "@/lib/api/client";
import { load } from "@/lib/data";

type Props = { params: Promise<{ locale: string; id: string }> };

async function Contract({ id }: { id: string }) {
  const t = await getTranslations("signatures");
  const contract = await load(
    (await api()).GET("/v1/contracts/{contract_id}", { params: { path: { contract_id: id } } }),
  );
  const ready = contract.can_countersign && contract.document_sha256 && contract.body_html?.trim();
  return (
    <div className="grid gap-6 lg:grid-cols-[2fr_1fr]">
      <Card>
        <CardHeader className="flex-row flex-wrap items-center justify-between gap-2">
          <CardTitle>
            <BookOpen aria-hidden className="me-2 inline-block size-4 shrink-0 align-[-0.15em] text-muted" />
            {t("read")}
          </CardTitle>
          {ready && contract.status === "sent" ? (
            <Badge tone="product" dot>
              {t("employerFirst")}
            </Badge>
          ) : (
            <StatusBadge kind="contract" value={contract.status} />
          )}
        </CardHeader>
        <CardContent>
          {/* rendered by the API from an approved template; variables are escaped there */}
          <article
            tabIndex={0}
            className="prose-contract max-h-[36rem] overflow-y-auto rounded-control bg-sunken p-4 text-sm leading-7"
            dangerouslySetInnerHTML={{ __html: contract.body_html ?? "" }}
          />
        </CardContent>
      </Card>
      <Card className="self-start">
        <CardContent className="grid gap-4 pt-6">
          {ready ? (
            <>
              <div className="grid gap-1">
                <p className="text-xs text-muted">{t("hash")}</p>
                <p className="num-latin break-all text-xs" dir="ltr">
                  {contract.document_sha256}
                </p>
              </div>
              <SignPanel
                askCode={countersignChallenge.bind(null, contract.id, contract.document_sha256 ?? "")}
                sign={countersign.bind(null, contract.id, contract.document_sha256 ?? "")}
              />
            </>
          ) : (
            <Alert tone="info">{t("notReady")}</Alert>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

export default async function SignContractPage({ params }: Props) {
  const { locale, id } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("signatures");
  return (
    <>
      <PageHeader
        title={t("sign")}
        renderLink={crumbLink}
        breadcrumbs={[{ label: t("title"), href: "/signatures" }, { label: t("sign") }]}
      />
      <Suspense fallback={<SkeletonCards count={2} />}>
        <Contract id={id} />
      </Suspense>
    </>
  );
}
