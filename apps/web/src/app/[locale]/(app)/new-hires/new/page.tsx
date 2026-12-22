import { todayIsoInTehran } from "@resana/ui/jalali";
import { PageHeader } from "@resana/ui/page-header";
import { SkeletonCards } from "@resana/ui/skeleton";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { crumbLink } from "@/components/crumbs";
import { HireForm } from "@/components/hire-form";
import { createHire } from "@/lib/actions";
import { getMe, roles } from "@/lib/session";
import { api } from "@/lib/api/client";

type Props = { params: Promise<{ locale: string }> };

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "hireForm" });
  return { title: t("title") };
}

async function Form() {
  const me = await getMe();
  if (!me || !roles(me).hr) {
    const t = await getTranslations("hireForm");
    return (
      <p role="status" data-slot="restricted-action" className="rounded-xl border border-line p-5">
        {t("needAccess")}
      </p>
    );
  }
  const client = await api();
  const [{ data }, people] = await Promise.all([
    client.GET("/v1/settings/{section}", { params: { path: { section: "employer" } } }),
    client.GET("/v1/members/hiring"),
  ]);
  const workplaces = Array.isArray(data?.workplaces) ? (data.workplaces as { id: string; name: string }[]) : [];
  const start = new Date(`${todayIsoInTehran()}T00:00:00Z`);
  start.setUTCDate(start.getUTCDate() + 14);
  return (
    <HireForm
      action={createHire}
      workplaces={workplaces.map((w) => ({ value: w.id, label: w.name }))}
      members={
        people.data?.map((person) => ({
          value: person.user_id,
          label: [person.name, person.department, person.title, person.employee_code].filter(Boolean).join(" · "),
        })) ?? []
      }
      unavailable={!people.data}
      defaultStart={start.toISOString().slice(0, 10)}
    />
  );
}

export default async function NewHirePage({ params }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("hireForm");
  const nav = await getTranslations("shell");
  return (
    <>
      <PageHeader
        title={t("title")}
        description={t("description")}
        renderLink={crumbLink}
        breadcrumbs={[{ label: nav("newHires"), href: "/new-hires" }, { label: t("title") }]}
      />
      <Suspense fallback={<SkeletonCards count={2} />}>
        <Form />
      </Suspense>
    </>
  );
}
