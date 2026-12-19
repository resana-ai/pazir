import { Alert } from "@resana/ui/alert";
import { PublicShell } from "@resana/ui/app-shell";
import { Button } from "@resana/ui/button";
import { Card, CardContent } from "@resana/ui/card";
import { ProductIcon } from "@resana/ui/product-icon";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { WelcomeLanguage } from "@/components/welcome-language";
import { BASE_PATH, BRAND_ID } from "@/lib/constants";

interface Texts {
  title: string;
  body: string;
  failedTitle: string;
  failedBody: string;
}

function Outcome({ failed, texts }: { failed: boolean; texts: Texts }) {
  return (
    <>
      <h1 className="text-xl font-bold">{failed ? texts.failedTitle : texts.title}</h1>
      {failed ? <Alert tone="danger">{texts.failedBody}</Alert> : <p className="text-sm text-muted">{texts.body}</p>}
    </>
  );
}

/** Whether the sign-in failed is in the address, read at request time; the rest is prerendered. */
async function OutcomeOf({ searchParams, texts }: { searchParams: Promise<{ auth?: string }>; texts: Texts }) {
  const { auth } = await searchParams;
  return <Outcome failed={auth === "failed"} texts={texts} />;
}

/**
 * Outside the portal: after signing out, or when a sign-in did not complete (a public page, so a
 * failed sign-in never loops back to Resana on its own), with one way back in.
 */
export default async function SignedOut({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string }>;
  searchParams: Promise<{ auth?: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("signedOut");
  const texts = { title: t("title"), body: t("body"), failedTitle: t("failedTitle"), failedBody: t("failedBody") };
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
      <Card>
        <CardContent className="grid gap-3 pt-6">
          <Suspense fallback={<Outcome failed={false} texts={texts} />}>
            <OutcomeOf searchParams={searchParams} texts={texts} />
          </Suspense>
          <Button asChild>
            {/* a full page load: the route handler redirects to "Sign in with Resana" */}
            <a href={`${BASE_PATH}/api/auth/login?returnTo=${locale === "en" ? "/en" : "/"}`}>{t("signIn")}</a>
          </Button>
        </CardContent>
      </Card>
    </PublicShell>
  );
}
