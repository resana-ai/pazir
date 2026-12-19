import { LoadingScreen } from "@resana/ui/loading";
import { ProductIcon } from "@resana/ui/product-icon";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { type ReactNode, Suspense } from "react";
import { AwaitingInvitation, PortalShell } from "@/components/portal-shell";
import { redirect as goTo } from "next/navigation";
import { BRAND_ID } from "@/lib/constants";
import { loginForRequest } from "@/lib/login";
import { portalState } from "@/lib/session";

async function Claimed({ children, locale }: { children: ReactNode; locale: string }) {
  const state = await portalState();
  if (state.kind === "signed-out") return goTo(await loginForRequest(locale));
  if (state.kind === "no-invitation") return <AwaitingInvitation />;
  const pending = state.me.steps.filter((s) => s.status === "action" || s.status === "todo");
  const documents = pending.find((s) => s.key === "documents");
  const remaining = documents?.remaining;
  return (
    <PortalShell
      brand={
        <>
          <ProductIcon product={BRAND_ID} size={32} />
          <span className="truncate text-sm font-bold">{state.me.company}</span>
        </>
      }
      pending={{
        contract: pending.some((s) => s.key === "contract") ? 1 : 0,
        documents:
          typeof remaining === "number" && Number.isSafeInteger(remaining) && remaining > 0
            ? remaining
            : documents
              ? 1
              : 0,
      }}
    >
      {children}
    </PortalShell>
  );
}

export default async function PortalLayout({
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
                    href={lang === "fa" ? "/welcome/help/portal" : "/welcome/en/help/portal"}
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
      <Claimed locale={locale}>{children}</Claimed>
    </Suspense>
  );
}
