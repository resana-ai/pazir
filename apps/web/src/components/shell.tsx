"use client";

import { assistantWorkspace } from "@/lib/copilot-link";
import { CopilotDock, askCopilot } from "@resana/ui/ai";
import { AppShell, type NavSection } from "@resana/ui/app-shell";
import { Avatar } from "@resana/ui/avatar";
import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@resana/ui/dropdown-menu";
import { localizeDigits } from "@resana/ui/format";
import { LocaleSwitcher } from "@resana/ui/locale-switcher";
import { ThemeToggle } from "@resana/ui/theme";
import {
  BarChart3,
  CalendarDays,
  ClipboardList,
  FileSignature,
  FileText,
  Inbox,
  LayoutList,
  ListChecks,
  Bell,
  LogOut,
  ScrollText,
  Settings,
  Sun,
  Users,
  UserCheck,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import type { ComponentProps, ReactNode } from "react";
import { CommandField, CommandPalette, CopilotStrip, suggestionsFor } from "@/components/command-palette";
import { Link, usePathname, useRouter } from "@/i18n/navigation";

/** Items waiting in each queue, shown as badges in the menu (handbook: queues with counters). */
export interface QueueCounts {
  drafts?: number;
  signatures?: number;
  tasks?: number;
  probation?: number;
}

function ShellLink({ href, ...props }: Omit<ComponentProps<typeof Link>, "href"> & { href: string }) {
  return <Link href={href as ComponentProps<typeof Link>["href"]} {...props} />;
}

export function Shell({
  brand,
  userName,
  copilotOwner,
  organization,
  organizationName,
  counts = {},
  hr = true,
  legal = false,
  signatory = false,
  copilotUrl = null,
  noticesUrl = null,
  children,
}: {
  brand: ReactNode;
  userName: string;
  copilotOwner: string;
  organization?: string | null;
  organizationName?: string | null;
  counts?: QueueCounts;
  /** Core's copilot on the Resana Hire Stack; the command menu then also asks Resana Copilot. */
  copilotUrl?: string | null;
  /** Core's page for what reaches this person outside the app. */
  noticesUrl?: string | null;
  /** People operations see the setup section; managers, IT and signatories only their queues. */
  hr?: boolean;
  /** Legal reviewers (not HR) see the templates and letters they approve. */
  legal?: boolean;
  /** Only active signatories can open the personal contract queue. */
  signatory?: boolean;
  children: ReactNode;
}) {
  const t = useTranslations("shell");
  const locale = useLocale() as "fa" | "en";
  const pathname = usePathname();
  const workspace = assistantWorkspace(copilotUrl, organization, locale);
  const router = useRouter();
  const count = (value?: number) =>
    value ? (
      <Badge tone="product" aria-hidden>
        {localizeDigits(value, locale)}
      </Badge>
    ) : undefined;
  const nav: NavSection[] = [
    {
      items: [
        { href: "/dashboard", label: t("dashboard"), icon: <Sun /> },
        { href: "/new-hires", label: t("newHires"), icon: <Users /> },
        { href: "/calendar", label: t("calendar"), icon: <CalendarDays /> },
        ...(hr ? [{ href: "/drafts", label: t("drafts"), icon: <Inbox />, badge: count(counts.drafts) }] : []),
      ],
    },
    {
      title: t("sectionQueues"),
      items: [
        { href: "/tasks", label: t("tasks"), icon: <ListChecks />, badge: count(counts.tasks) },
        ...(signatory
          ? [{ href: "/signatures", label: t("signatures"), icon: <FileSignature />, badge: count(counts.signatures) }]
          : []),
        { href: "/probation", label: t("probation"), icon: <UserCheck />, badge: count(counts.probation) },
      ],
    },
    ...(hr
      ? [
          {
            title: t("sectionSetup"),
            items: [
              { href: "/templates", label: t("templates"), icon: <FileText /> },
              { href: "/letters", label: t("letters"), icon: <ScrollText /> },
              { href: "/onboarding-templates", label: t("onboardingTemplates"), icon: <ClipboardList /> },
              { href: "/reports", label: t("reports"), icon: <BarChart3 /> },
              { href: "/settings", label: t("settings"), icon: <Settings /> },
            ],
          },
        ]
      : [
          ...(legal
            ? [
                {
                  title: t("sectionLegal"),
                  items: [
                    { href: "/templates", label: t("templates"), icon: <FileText /> },
                    { href: "/letters", label: t("letters"), icon: <ScrollText /> },
                  ],
                },
              ]
            : []),
          { items: [{ href: "/reports", label: t("reports"), icon: <LayoutList /> }] },
        ]),
  ];
  const pages = nav.flatMap((section) => section.items.map((item) => ({ href: item.href, label: item.label })));
  return (
    <>
      <AppShell
        brand={brand}
        nav={nav}
        pathname={pathname}
        linkComponent={ShellLink}
        navLabel={t("navigation")}
        topbarStart={
          <CommandField locale={locale} copilot={Boolean(copilotUrl)} product="pazira" pathname={pathname} />
        }
        copilot={
          workspace
            ? {
                href: workspace,
                label: locale === "fa" ? "دستیار پذیرا" : "Pazira assistant",
                onOpen: () => askCopilot(),
              }
            : undefined
        }
        banner={
          copilotUrl ? (
            <CopilotStrip
              key={pathname}
              url={copilotUrl}
              product="pazira"
              locale={locale}
              pathname={pathname}
              inPlace
            />
          ) : null
        }
        topbarEnd={
          <>
            <CommandField locale={locale} copilot={Boolean(copilotUrl)} compact />
            <LocaleSwitcher
              options={[
                { locale: "fa", href: pathname === "/" ? "/" : pathname },
                { locale: "en", href: `/en${pathname === "/" ? "" : pathname}` },
              ]}
            />
            <ThemeToggle />
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button variant="ghost" size="icon" aria-label={t("account")} data-slot="workspace-account">
                  <Avatar name={userName} size="sm" />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent className="max-w-[min(20rem,calc(100vw-1.5rem))]">
                <DropdownMenuLabel className="whitespace-normal [overflow-wrap:anywhere]">
                  <bdi className="block text-sm font-semibold text-fg">{userName}</bdi>
                  {organizationName ? (
                    <bdi data-slot="account-organization" className="mt-1 block">
                      {organizationName}
                    </bdi>
                  ) : null}
                </DropdownMenuLabel>
                <DropdownMenuSeparator />
                {noticesUrl ? (
                  <DropdownMenuItem asChild>
                    <a href={noticesUrl} target="_blank" rel="noreferrer">
                      <Bell /> {t("noticeSettings")}
                    </a>
                  </DropdownMenuItem>
                ) : null}
                <form action="/api/auth/logout" method="post">
                  <DropdownMenuItem asChild>
                    <button type="submit" className="w-full">
                      <LogOut /> {t("signOut")}
                    </button>
                  </DropdownMenuItem>
                </form>
              </DropdownMenuContent>
            </DropdownMenu>
          </>
        }
      >
        {children}
      </AppShell>
      <CommandPalette
        url={copilotUrl}
        product="pazira"
        pathname={pathname}
        locale={locale}
        inPlace={Boolean(copilotUrl)}
        links={pages}
        onNavigate={(href) => router.push(href as Parameters<typeof router.push>[0])}
      />
      {copilotUrl ? (
        <CopilotDock
          product="pazira"
          key={copilotOwner}
          owner={copilotOwner}
          productName={locale === "fa" ? "پذیرا" : "Pazira"}
          locale={locale === "fa" ? "fa" : "en"}
          pathname={pathname}
          suggestions={suggestionsFor("pazira", locale === "fa" ? "fa" : "en", pathname)}
          fullHref={workspace}
        />
      ) : null}
    </>
  );
}
