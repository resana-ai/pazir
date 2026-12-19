"use client";

import { type MobileTab, MobileShell, PublicShell } from "@resana/ui/app-shell";
import { Button } from "@resana/ui/button";
import { Card, CardContent } from "@resana/ui/card";
import { LocaleSwitcher } from "@resana/ui/locale-switcher";
import { ProductIcon } from "@resana/ui/product-icon";
import { ThemeToggle } from "@resana/ui/theme";
import { CalendarDays, FileSignature, FolderUp, Home, LogOut, Users } from "lucide-react";
import { useTranslations } from "next-intl";
import type { ComponentProps, ReactNode } from "react";
import { Link, usePathname } from "@/i18n/navigation";
import { BASE_PATH, BRAND_ID } from "@/lib/constants";

function TabLink({ href, ...props }: Omit<ComponentProps<typeof Link>, "href"> & { href: string }) {
  return <Link href={href as ComponentProps<typeof Link>["href"]} {...props} />;
}

function AccountActions({ showLabel = false }: { showLabel?: boolean }) {
  const t = useTranslations("shell");
  const pathname = usePathname();
  const path = pathname === "/" ? "" : pathname;
  return (
    <>
      <LocaleSwitcher
        options={[
          { locale: "fa", href: BASE_PATH + path },
          { locale: "en", href: BASE_PATH + "/en" + path },
        ]}
      />
      <ThemeToggle />
      <form action={`${BASE_PATH}/api/auth/logout`} method="post">
        <Button
          type="submit"
          variant={showLabel ? "outline" : "ghost"}
          size={showLabel ? "md" : "icon"}
          aria-label={t("signOut")}
        >
          <LogOut aria-hidden />
          {showLabel && t("signOut")}
        </Button>
      </form>
    </>
  );
}

export function AwaitingInvitation() {
  const t = useTranslations("claim");
  return (
    <PublicShell
      width="sm"
      header={
        <>
          <ProductIcon product={BRAND_ID} size={40} />
          <div className="flex items-center gap-1 [&_button]:min-h-11 [&_button]:min-w-11">
            <AccountActions showLabel />
          </div>
        </>
      }
    >
      <Card>
        <CardContent className="grid gap-3 pt-6">
          <h1 className="text-xl font-bold">{t("title")}</h1>
          <p className="text-sm leading-7 text-muted">{t("noInvitation")}</p>
        </CardContent>
      </Card>
    </PublicShell>
  );
}

/** Phone-first frame of the portal: the company up top, the steps that matter as bottom tabs. */
export function PortalShell({
  brand,
  pending = {},
  children,
}: {
  brand: ReactNode;
  pending?: Record<string, number>;
  children: ReactNode;
}) {
  const t = useTranslations("shell");
  const pathname = usePathname();
  const tabs: MobileTab[] = [
    { href: "/", label: t("home"), icon: <Home />, exact: true },
    { href: "/contract", label: t("contract"), icon: <FileSignature />, badge: pending.contract },
    { href: "/documents", label: t("documents"), icon: <FolderUp />, badge: pending.documents },
    { href: "/first-week", label: t("firstWeek"), icon: <CalendarDays /> },
    { href: "/team", label: t("team"), icon: <Users /> },
  ];
  return (
    <MobileShell
      brand={brand}
      tabs={tabs}
      pathname={pathname}
      linkComponent={TabLink}
      navLabel={t("navigation")}
      actions={<AccountActions />}
    >
      {children}
    </MobileShell>
  );
}
