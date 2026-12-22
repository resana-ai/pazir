import { Button } from "@resana/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { localizeDigits } from "@resana/ui/format";
import { PageHeader } from "@resana/ui/page-header";
import { SkeletonCards } from "@resana/ui/skeleton";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { GitCompare, History } from "lucide-react";
import { Suspense } from "react";
import { CopyTemplate } from "@/components/copy-template";
import { crumbLink } from "@/components/crumbs";
import { Day } from "@/components/day";
import { TemplateStatus } from "@/components/status";
import { Link } from "@/i18n/navigation";
import { copyBaseTemplate } from "@/lib/actions";
import { canCopyTemplate } from "@/lib/template-access";
import { getMe } from "@/lib/session";
import { api } from "@/lib/api/client";
import { load } from "@/lib/data";
import { clausesOf } from "@/lib/diff";

type Props = { params: Promise<{ locale: string; id: string }> };

async function Template({ id }: { id: string }) {
  const t = await getTranslations("templates");
  const nav = await getTranslations("shell");
  const locale = (await getLocale()) as "fa" | "en";
  const client = await api();
  const template = await load(
    client.GET("/v1/contract-templates/{template_id}", { params: { path: { template_id: id } } }),
  );
  const me = template.base ? await getMe() : null;
  const latest = [...template.versions].sort((a, b) => b.number - a.number)[0];
  const version = latest
    ? await load(client.GET("/v1/template-versions/{version_id}", { params: { path: { version_id: latest.id } } }))
    : null;
  return (
    <>
      <PageHeader
        title={template.name}
        description={template.description ?? undefined}
        renderLink={crumbLink}
        breadcrumbs={[{ label: nav("templates"), href: "/templates" }, { label: template.name }]}
        actions={
          latest && template.versions.length > 1 ? (
            <Button asChild variant="outline">
              <Link href={`/templates/${template.id}/versions/${latest.id}`}>
                <GitCompare aria-hidden /> {t("diff.compare")}
              </Link>
            </Button>
          ) : null
        }
      />
      {me?.org_id && latest && canCopyTemplate(me, me.org_id, me.id) ? (
        <CopyTemplate
          key={JSON.stringify([me.org_id, me.id, template.id])}
          action={copyBaseTemplate.bind(null, template.id, me.org_id, me.id)}
        />
      ) : null}
      <div className="grid gap-6 lg:grid-cols-[1fr_2fr]">
        <Card className="self-start">
          <CardHeader>
            <CardTitle icon={<History aria-hidden />}>{t("versions")}</CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="grid gap-3 text-sm">
              {template.versions.map((v) => (
                <li key={v.id} className="flex flex-wrap items-center justify-between gap-2">
                  <Link
                    href={`/templates/${template.id}/versions/${v.id}`}
                    className="font-medium text-accent hover:underline"
                  >
                    {t("version", { number: localizeDigits(v.number, locale) })}
                  </Link>
                  <TemplateStatus base={template.base} value={v.status} />
                  <span className="w-full text-xs text-muted">
                    {v.title}
                    {template.base ? null : (
                      <>
                        {" "}
                        · <Day value={v.approved_at} />
                      </>
                    )}
                  </span>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
        {version ? (
          <Card>
            <CardHeader>
              <CardTitle>
                {t("clauses")} — {version.title}
              </CardTitle>
            </CardHeader>
            <CardContent>
              {template.base ? <p className="mb-3 text-sm text-muted">{t("notReviewed")}</p> : null}
              <ol
                dir={template.language === "fa" ? "rtl" : "ltr"}
                lang={template.language}
                className="grid list-inside list-decimal gap-3 text-sm leading-7"
              >
                {clausesOf(version.clauses).map((clause) => (
                  <li key={clause.id}>
                    <strong>{clause.title}</strong> <span className="text-muted">{clause.body}</span>
                  </li>
                ))}
              </ol>
            </CardContent>
          </Card>
        ) : null}
      </div>
    </>
  );
}

export default async function TemplatePage({ params }: Props) {
  const { locale, id } = await params;
  setRequestLocale(locale);
  return (
    <Suspense fallback={<SkeletonCards count={2} />}>
      <Template id={id} />
    </Suspense>
  );
}
