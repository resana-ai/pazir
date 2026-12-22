import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@resana/ui/card";
import { DoorOpen } from "lucide-react";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { PageDraft } from "@/components/page-ai";
import { PortalForm } from "@/components/record-forms";
import { savePortal } from "@/lib/actions";
import { api } from "@/lib/api/client";
import { load } from "@/lib/data";

type Props = { params: Promise<{ locale: string }> };

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "settings" });
  return { title: t("portal") };
}

export default async function PortalSettingsPage({ params }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("settings");
  const portal = await load((await api()).GET("/v1/settings/{section}", { params: { path: { section: "portal" } } }));
  return (
    <Card className="max-w-3xl">
      <CardHeader>
        <CardTitle icon={<DoorOpen aria-hidden />}>{t("portal")}</CardTitle>
        <CardDescription>{t("portalHint")}</CardDescription>
      </CardHeader>
      <CardContent>
        <PortalForm
          action={savePortal}
          values={portal as { welcome_fa?: string; welcome_en?: string; hr_contact?: string }}
          draftFa={
            <PageDraft
              locale="fa"
              target="welcome_fa"
              surface="welcome_note"
              label={locale === "fa" ? "نوشتن با هوش مصنوعی" : "Write the Persian note with AI"}
              instruction="Write a warm welcome of two or three sentences in Persian that a new hire reads on the first page of their onboarding portal. Mention the HR contact from the form if there is one. No promises about pay or benefits."
            />
          }
          draftEn={
            <PageDraft
              locale="en"
              target="welcome_en"
              surface="welcome_note"
              label={locale === "fa" ? "نوشتن متن انگلیسی با هوش مصنوعی" : "Write the English note with AI"}
              instruction="Write a warm welcome of two or three sentences in English that a new hire reads on the first page of their onboarding portal. Mention the HR contact from the form if there is one. No promises about pay or benefits."
            />
          }
        />
      </CardContent>
    </Card>
  );
}
