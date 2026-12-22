import { Badge } from "@resana/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { localizeDigits } from "@resana/ui/format";
import { PageHeader } from "@resana/ui/page-header";
import { SkeletonCards } from "@resana/ui/skeleton";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { api } from "@/lib/api/client";
import { load } from "@/lib/data";

type Props = { params: Promise<{ locale: string }> };

interface TemplateTask {
  id?: string;
  title_fa?: string;
  title_en?: string;
  owner_role?: string;
  offset_days?: number;
}

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "onboardingTemplates" });
  return { title: t("title") };
}

async function Templates() {
  const t = await getTranslations("onboardingTemplates");
  const roles = await getTranslations("status.role");
  const locale = (await getLocale()) as "fa" | "en";
  const list = await load((await api()).GET("/v1/onboarding-templates"));
  if (list.items.length === 0) return <p className="text-sm text-muted">{t("empty")}</p>;
  return (
    <div className="grid gap-4 xl:grid-cols-2">
      {list.items.map((template) => {
        const tasks = (template.tasks as TemplateTask[]).toSorted(
          (a, b) => (a.offset_days ?? 0) - (b.offset_days ?? 0),
        );
        return (
          <Card key={template.id}>
            <CardHeader className="flex-row flex-wrap items-center justify-between gap-2">
              <CardTitle className="text-base">{template.name}</CardTitle>
              <div className="flex gap-1.5">
                {template.is_default ? <Badge tone="product">{t("default")}</Badge> : null}
                <Badge>{t("tasks", { count: tasks.length })}</Badge>
              </div>
            </CardHeader>
            <CardContent>
              <ol className="grid gap-2 text-sm">
                {tasks.map((task, index) => (
                  <li key={task.id ?? index} className="flex items-center justify-between gap-3">
                    <span>{locale === "en" ? (task.title_en ?? task.title_fa) : task.title_fa}</span>
                    <span className="flex shrink-0 items-center gap-1.5 text-xs text-muted">
                      <Badge tone="outline">
                        {task.owner_role && roles.has(task.owner_role) ? roles(task.owner_role) : task.owner_role}
                      </Badge>
                      {localizeDigits(task.offset_days ?? 0, locale)}
                    </span>
                  </li>
                ))}
              </ol>
            </CardContent>
          </Card>
        );
      })}
    </div>
  );
}

export default async function OnboardingTemplatesPage({ params }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("onboardingTemplates");
  return (
    <>
      <PageHeader title={t("title")} description={t("description")} />
      <Suspense fallback={<SkeletonCards count={2} />}>
        <Templates />
      </Suspense>
    </>
  );
}
