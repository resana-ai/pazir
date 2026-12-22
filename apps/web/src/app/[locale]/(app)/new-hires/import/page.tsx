import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@resana/ui/card";
import { PageHeader } from "@resana/ui/page-header";
import { Columns3 } from "lucide-react";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { crumbLink } from "@/components/crumbs";
import { ImportWizard } from "@/components/import-actions";
import { importNewHires } from "@/lib/actions";

type Props = { params: Promise<{ locale: string }> };

const REQUIRED = ["name", "mobile", "title", "startDate"] as const;
const OPTIONAL = ["email", "department", "workplace", "kind", "manager", "buddy"] as const;

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "import" });
  return { title: t("title") };
}

/** «ورود CSV»: up to 500 rows, a dry run with a report per row, then drafts (nobody is messaged). */
export default async function ImportPage({ params }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("import");
  const nav = await getTranslations("shell");
  return (
    <>
      <PageHeader
        title={t("title")}
        description={t("description")}
        renderLink={crumbLink}
        breadcrumbs={[{ label: nav("newHires"), href: "/new-hires" }, { label: t("title") }]}
      />
      <div className="grid gap-6 lg:grid-cols-[2fr_1fr] lg:items-start">
        <ImportWizard importFile={importNewHires} />
        <Card>
          <CardHeader>
            <CardTitle icon={<Columns3 aria-hidden />}>{t("columns")}</CardTitle>
            <CardDescription>{t("columnsBody")}</CardDescription>
          </CardHeader>
          <CardContent className="grid gap-4 text-sm">
            <div className="grid gap-1.5">
              <p className="font-medium">{t("required")}</p>
              <ul className="grid list-inside list-disc gap-1 text-muted">
                {REQUIRED.map((column) => (
                  <li key={column}>{t(`column.${column}`)}</li>
                ))}
              </ul>
            </div>
            <div className="grid gap-1.5">
              <p className="font-medium">{t("optional")}</p>
              <ul className="grid list-inside list-disc gap-1 text-muted">
                {OPTIONAL.map((column) => (
                  <li key={column}>{t(`column.${column}`)}</li>
                ))}
              </ul>
            </div>
          </CardContent>
        </Card>
      </div>
    </>
  );
}
