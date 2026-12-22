import { notFound } from "next/navigation";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { CompanionSettings } from "@/components/companion-settings";
import { legacyCore } from "@/lib/legacy-core";
import { getMe, roles } from "@/lib/session";

type Props = { params: Promise<{ locale: string }> };

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "companion" });
  return { title: t("title") };
}

/** Pair this browser with the company so the Resana companion can fill new-hire forms on any site. */
export default async function CompanionSettingsPage({ params }: Props) {
  if (!legacyCore()) notFound(); // the companion is the previous Core's
  const { locale } = await params;
  setRequestLocale(locale);
  const me = await getMe();
  const coreUrl = (process.env.RESANA_CORE_PUBLIC_URL || process.env.OIDC_ISSUER || "").replace(/\/+$/, "");
  return <CompanionSettings coreUrl={coreUrl} manager={me ? roles(me).admin : false} />;
}
