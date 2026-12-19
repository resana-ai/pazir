import { Alert } from "@resana/ui/alert";
import { PublicShell } from "@resana/ui/app-shell";
import { Button } from "@resana/ui/button";
import { Card, CardContent } from "@resana/ui/card";
import { ProductIcon } from "@resana/ui/product-icon";
import { ArrowRight } from "lucide-react";
import { redirect } from "next/navigation";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { WelcomeLanguage } from "@/components/welcome-language";
import { claimInvitation } from "@/lib/actions";
import { BASE_PATH, BRAND_ID } from "@/lib/constants";
import { portalState } from "@/lib/session";

type Props = { params: Promise<{ locale: string; code: string }>; searchParams: Promise<{ failed?: string }> };

/** «/welcome/<code>»: the link from the invitation SMS or email. */
async function Invitation({ params, searchParams }: Props) {
  const { locale, code } = await params;
  setRequestLocale(locale);
  const { failed } = await searchParams;
  const t = await getTranslations("claim");
  const safe = /^[\w-]{8,128}$/.test(code) ? code : "";
  const prefix = locale === "en" ? "/en" : "";
  const invitationPath = `${prefix}/${safe}`;
  // A stale cookie needs a new sign-in. A valid account without a claimed invite may continue.
  const signedIn = Boolean(safe) && (await portalState()).kind !== "signed-out";

  async function claim() {
    "use server";
    const result = await claimInvitation(safe);
    if (!result.ok) redirect(`${invitationPath}?failed=1`);
    redirect(result.data?.consent_required ? `${prefix}/consent` : prefix || "/");
  }

  return (
    <Card>
      <CardContent className="grid gap-4 pt-6">
        <h1 className="text-xl font-bold">{t("title")}</h1>
        <p className="text-sm leading-7 text-muted">{t("body")}</p>
        {failed || !safe ? <Alert tone="danger">{t("failed")}</Alert> : null}
        {safe && signedIn ? (
          <form action={claim}>
            <Button type="submit" block size="lg">
              <ArrowRight aria-hidden className="rtl:rotate-180" />
              {t("continue")}
            </Button>
          </form>
        ) : null}
        {safe && !signedIn ? (
          <Button asChild block size="lg">
            {/* a full page load: the route handler redirects to "Sign in with Resana" */}
            <a href={`${BASE_PATH}/api/auth/login?returnTo=${encodeURIComponent(invitationPath)}`}>{t("continue")}</a>
          </Button>
        ) : null}
      </CardContent>
    </Card>
  );
}

export default function InvitationPage(props: Props) {
  return (
    <PublicShell
      header={
        <>
          <ProductIcon product={BRAND_ID} size={48} />
          <Suspense fallback={null}>
            <WelcomeLanguage />
          </Suspense>
        </>
      }
      width="sm"
    >
      <Suspense>
        <Invitation {...props} />
      </Suspense>
    </PublicShell>
  );
}
