import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@resana/ui/card";
import { Building2, MapPin } from "lucide-react";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { EmployerForm, type EmployerValues } from "@/components/record-forms";
import { saveEmployer } from "@/lib/actions";
import { api } from "@/lib/api/client";
import { load } from "@/lib/data";
import { memberOptions } from "@/lib/members";

type Props = { params: Promise<{ locale: string }> };

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "settings" });
  return { title: t("employer") };
}

export default async function EmployerSettingsPage({ params }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("settings");
  const client = await api();
  const [employer, people] = await Promise.all([
    load(
      client.GET("/v1/settings/{section}", { params: { path: { section: "employer" } } }),
    ) as Promise<EmployerValues>,
    client.GET("/v1/members"),
  ]);
  const workplaces = employer.workplaces ?? [];
  return (
    <div className="grid gap-6 lg:grid-cols-[2fr_1fr] lg:items-start">
      <Card>
        <CardHeader>
          <CardTitle icon={<Building2 aria-hidden />}>{t("employer")}</CardTitle>
          <CardDescription>{t("employerHint")}</CardDescription>
        </CardHeader>
        <CardContent>
          <EmployerForm action={saveEmployer} values={employer} members={memberOptions(people.data?.items ?? [])} />
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle icon={<MapPin aria-hidden />}>{t("workplaces")}</CardTitle>
          <CardDescription>{t("workplacesHint")}</CardDescription>
        </CardHeader>
        <CardContent>
          {workplaces.length === 0 ? (
            <p className="text-sm text-muted">{t("workplacesEmpty")}</p>
          ) : (
            <ul className="grid gap-3 text-sm">
              {workplaces.map((workplace) => (
                <li key={workplace.id}>
                  <p className="font-medium">{workplace.name}</p>
                  {workplace.address ? <p className="text-xs text-muted">{workplace.address}</p> : null}
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
