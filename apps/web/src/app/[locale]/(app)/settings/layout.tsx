import { PageHeader } from "@resana/ui/page-header";
import { Skeleton, SkeletonCards } from "@resana/ui/skeleton";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { type ReactNode, Suspense } from "react";
import { TabNav } from "@/components/tab-nav";
import { legacyCore } from "@/lib/legacy-core";
import { getMe, roles } from "@/lib/session";

type Props = { children: ReactNode; params: Promise<{ locale: string }> };

/** The settings areas as their own pages; webhooks only for owners and admins. */
async function Sections() {
  const t = await getTranslations("settings");
  const me = await getMe();
  const admin = me ? roles(me).admin : false;
  const tabs = [
    { href: "/settings/employer", label: t("tabs.employer") },
    { href: "/settings/signatories", label: t("tabs.signatories") },
    { href: "/settings/documents", label: t("tabs.documents") },
    { href: "/settings/portal", label: t("tabs.portal") },
    { href: "/settings/handbook", label: t("tabs.handbook") },
    ...(legacyCore() ? [{ href: "/settings/companion", label: t("tabs.companion") }] : []),
    ...(admin ? [{ href: "/settings/webhooks", label: t("tabs.webhooks") }] : []),
  ];
  return <TabNav label={t("sections")} tabs={tabs} />;
}

export default async function SettingsLayout({ children, params }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("settings");
  return (
    <>
      <PageHeader title={t("title")} description={t("description")} />
      <Suspense fallback={<Skeleton className="mb-6 h-11 w-full" />}>
        <Sections />
      </Suspense>
      <Suspense fallback={<SkeletonCards count={2} />}>{children}</Suspense>
    </>
  );
}
