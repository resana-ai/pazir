import { Badge } from "@resana/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@resana/ui/card";
import { localizeDigits } from "@resana/ui/format";
import { FileText, Users } from "lucide-react";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { api } from "@/lib/api/client";
import { load, loadIfAllowed } from "@/lib/data";
import { memberName } from "@/lib/members";

type Props = { params: Promise<{ locale: string }> };

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "settings" });
  return { title: t("documents") };
}

/** The documents asked of new hires, why, for how long; and who may read their content. */
export default async function DocumentSettingsPage({ params }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("settings");
  const lang = (await getLocale()) as "fa" | "en";
  const client = await api();
  const [documents, readers, people] = await Promise.all([
    load(client.GET("/v1/settings/documents")),
    loadIfAllowed(client.GET("/v1/settings/sensitive-readers")),
    client.GET("/v1/members"),
  ]);
  return (
    <div className="grid gap-6">
      <Card>
        <CardHeader>
          <CardTitle icon={<FileText aria-hidden />}>{t("documents")}</CardTitle>
          <CardDescription>{t("documentsHint")}</CardDescription>
        </CardHeader>
        <CardContent>
          <ul className="grid gap-3 text-sm md:grid-cols-2">
            {documents.items.map((doc) => (
              <li key={doc.id} className="grid gap-1.5 rounded-control border border-line p-3">
                <p className="flex flex-wrap items-center justify-between gap-2 font-medium">
                  {lang === "en" ? doc.title_en : doc.title_fa}
                  <span className="flex flex-wrap gap-1.5">
                    {doc.sensitivity === "high" ? <Badge tone="warning">{t("sensitive")}</Badge> : null}
                    {doc.enabled ? null : <Badge tone="neutral">{t("off")}</Badge>}
                  </span>
                </p>
                <p className="text-xs text-muted">{doc.justification || t("noJustification")}</p>
                <p className="text-xs text-muted">
                  {t("retentionDays", { days: localizeDigits(doc.retention_days, lang) })}
                  {doc.extraction_allowed ? ` · ${t("extraction")}` : ""}
                </p>
              </li>
            ))}
          </ul>
        </CardContent>
      </Card>
      {readers ? (
        <Card>
          <CardHeader>
            <CardTitle icon={<Users aria-hidden />}>{t("readers")}</CardTitle>
            <CardDescription>{t("readersHint")}</CardDescription>
          </CardHeader>
          <CardContent className="flex flex-wrap gap-2">
            {readers.user_ids.length === 0 ? (
              <p className="text-sm text-muted">{t("readersEmpty")}</p>
            ) : (
              readers.user_ids.map((user) => (
                <Badge key={user} tone="product">
                  {memberName(people.data?.items ?? [], user)}
                </Badge>
              ))
            )}
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}
