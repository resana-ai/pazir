import { LoadingScreen } from "@resana/ui/loading";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { type ReactNode, Suspense } from "react";
import { Brand } from "@/components/brand";
import { CompanyTheme } from "@/components/company-theme";
import { Shell } from "@/components/shell";
import { loginForRequest } from "@/lib/login";
import { redirect as goTo } from "next/navigation";
import { copilotUrl } from "@/lib/copilot";
import { queueCounts } from "@/lib/queues";
import { noticesUrl } from "@/lib/notices";
import { getMe, roles } from "@/lib/session";

async function SignedIn({ children }: { children: ReactNode }) {
  const me = await getMe();
  if (!me) return goTo(await loginForRequest());
  const org = me.orgs.find((o) => o.id === me.org_id);
  const { hr, legal, signatory } = roles(me);
  const counts = await queueCounts(hr, signatory);
  return (
    <>
      <CompanyTheme orgId={me.org_id} />
      <Shell
        brand={<Brand org={org?.name} />}
        userName={me.name}
        organization={me.org_id}
        organizationName={org?.name}
        copilotOwner={JSON.stringify([
          me.id,
          me.org_id,
          me.is_agent,
          [...me.scopes].sort(),
          [...me.relations].sort(),
          signatory,
        ])}
        counts={counts}
        hr={hr}
        legal={legal}
        signatory={signatory}
        noticesUrl={noticesUrl()}
        copilotUrl={copilotUrl()}
      >
        {children}
      </Shell>
    </>
  );
}

export default async function AppLayout({
  children,
  params,
}: {
  children: ReactNode;
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("common");
  return (
    <Suspense
      fallback={
        <div className="access-start">
          <noscript>
            <section data-access-help className="mx-auto grid max-w-lg gap-4 px-5 py-12">
              <h1 className="text-xl font-semibold">{t("scriptsTitle")}</h1>
              <p className="text-sm leading-7">{t("scriptsHelp")}</p>
              <nav className="grid gap-2 sm:grid-cols-2">
                {["fa", "en"].map((lang) => (
                  <a
                    key={lang}
                    className="inline-flex min-h-11 items-center justify-center rounded border border-line px-3"
                    href={lang === "fa" ? "/docs" : "/en/docs"}
                    hrefLang={lang}
                    lang={lang}
                    dir={lang === "fa" ? "rtl" : "ltr"}
                    rel="noreferrer"
                  >
                    {lang === "fa" ? "راهنمای فارسی" : "English guide"}
                  </a>
                ))}
              </nav>
            </section>
          </noscript>
          <LoadingScreen label={t("loading")} />
        </div>
      }
    >
      <SignedIn>{children}</SignedIn>
    </Suspense>
  );
}
