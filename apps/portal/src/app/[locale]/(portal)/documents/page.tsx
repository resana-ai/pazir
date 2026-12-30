import { Alert } from "@resana/ui/alert";
import { Badge, type BadgeTone } from "@resana/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { getLocale, getTranslations } from "next-intl/server";
import { Uploader } from "@/components/uploader";
import { completeUpload, startUpload } from "@/lib/actions";
import { api } from "@/lib/api/client";
import { pageData } from "@/lib/api/page-data";
import { requireMe } from "@/lib/steps";

type Props = { params: Promise<{ locale: string }> };

const TONE: Record<string, BadgeTone> = {
  requested: "warning",
  uploaded: "info",
  accepted: "success",
  rejected: "danger",
  waived: "neutral",
  purged: "neutral",
};

export default async function DocumentsPage({ params }: Props) {
  const { locale } = await params;
  await requireMe(locale);
  const t = await getTranslations("documents");
  const common = await getTranslations("common");
  const lang = (await getLocale()) as "fa" | "en";
  const data = pageData(await (await api()).GET("/v1/portal/documents"));
  return (
    <div className="grid gap-4">
      <h1 className="text-xl font-bold">{t("title")}</h1>
      <p className="text-sm leading-6 text-muted">{t("intro")}</p>
      {(data.items ?? []).map((doc) => (
        <Card
          key={doc.id}
          id={`document-${doc.id}`}
          tabIndex={-1}
          className="scroll-mt-20 [overflow-wrap:anywhere] target:border-fg"
        >
          <CardHeader className="flex-row items-center justify-between gap-2">
            <CardTitle className="text-base">{lang === "en" ? doc.title_en : doc.title_fa}</CardTitle>
            <Badge tone={TONE[doc.status] ?? "neutral"}>
              {t.has(`status.${doc.status}`) ? t(`status.${doc.status}`) : doc.status}
            </Badge>
          </CardHeader>
          <CardContent className="grid gap-3">
            <details className="text-xs text-muted">
              <summary className="inline-flex min-h-11 cursor-pointer items-center text-sm underline underline-offset-4">
                {common("why")}
              </summary>
              <p className="mt-1 leading-6">{doc.justification}</p>
            </details>
            <p className="text-sm text-muted">
              {doc.sensitivity === "high"
                ? lang === "fa"
                  ? "بررسی توسط مسئول مجاز مدارک حساس"
                  : "Reviewed by a designated sensitive document reviewer"
                : lang === "fa"
                  ? "بررسی توسط تیم منابع انسانی"
                  : "Reviewed by People Operations"}
            </p>
            {doc.reject_reason ? <Alert tone="danger">{t("reason", { reason: doc.reject_reason })}</Alert> : null}
            {doc.mismatch_count > 0 ? <Alert tone="warning">{t("mismatch")}</Alert> : null}
            {doc.status === "requested" || doc.status === "rejected" ? (
              <Uploader startUpload={startUpload.bind(null, doc.id)} completeUpload={completeUpload} />
            ) : null}
          </CardContent>
        </Card>
      ))}
    </div>
  );
}
