import { Badge } from "@resana/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { localizeDigits } from "@resana/ui/format";
import { PageHeader } from "@resana/ui/page-header";
import { SkeletonCards } from "@resana/ui/skeleton";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { TemplateStatus } from "@/components/status";
import { Link } from "@/i18n/navigation";
import { api } from "@/lib/api/client";
import { load } from "@/lib/data";

type Props = { params: Promise<{ locale: string }> };

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "templates" });
  return { title: t("title") };
}

async function Templates() {
  const t = await getTranslations("templates");
  const kinds = await getTranslations("status.employment");
  const locale = (await getLocale()) as "fa" | "en";
  const client = await api();
  const [base, own] = await Promise.all([
    load(client.GET("/v1/base-templates")),
    load(client.GET("/v1/contract-templates")),
  ]);
  const all = [...own.items, ...base.items.filter((b) => !own.items.some((o) => o.id === b.id))];
  if (all.length === 0) return <p className="text-sm text-muted">{t("empty")}</p>;
  return (
    <ul className="grid gap-4 lg:grid-cols-2">
      {all.map((template) => (
        <li key={template.id}>
          <Card interactive>
            <CardHeader className="flex-row flex-wrap items-center justify-between gap-2">
              <CardTitle className="text-base">
                <Link href={`/templates/${template.id}`} className="hover:text-accent">
                  {template.name}
                </Link>
              </CardTitle>
              <div className="flex gap-1.5">
                <Badge tone={template.base ? "product" : "outline"}>{template.base ? t("base") : t("org")}</Badge>
                <Badge>{kinds.has(template.kind) ? kinds(template.kind) : template.kind}</Badge>
              </div>
            </CardHeader>
            <CardContent className="grid gap-2 text-sm">
              {template.description ? <p className="text-muted">{template.description}</p> : null}
              {template.base ? <p className="text-xs text-muted">{t("notReviewed")}</p> : null}
              <p className="text-xs font-medium text-muted">{t("versions")}</p>
              <ul className="flex flex-wrap gap-2">
                {template.versions.map((version) => (
                  <li key={version.id} className="flex flex-wrap items-center gap-1.5">
                    <Link href={`/templates/${template.id}/versions/${version.id}`} className="hover:text-accent">
                      {t("version", { number: localizeDigits(version.number, locale) })}
                    </Link>
                    <TemplateStatus base={template.base} value={version.status} />
                  </li>
                ))}
              </ul>
            </CardContent>
          </Card>
        </li>
      ))}
    </ul>
  );
}

export default async function TemplatesPage({ params }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("templates");
  return (
    <>
      <PageHeader title={t("title")} description={t("description")} />
      <Suspense fallback={<SkeletonCards count={4} />}>
        <Templates />
      </Suspense>
    </>
  );
}
