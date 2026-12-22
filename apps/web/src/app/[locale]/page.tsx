import { Alert } from "@resana/ui/alert";
import { ArrowLeft, BriefcaseBusiness, CircleCheck, FilePenLine, Gift, Link2 } from "lucide-react";
import GuideArt from "@/components/guide-art";
import { PublicNav } from "@/components/public-nav";
import { Workflow } from "@/components/workflow";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";

/** Why the last try did not get in, from the address (read at request time; the rest is prerendered). */
async function SignInFailed({ searchParams, text }: { searchParams: Promise<{ auth?: string }>; text: string }) {
  const { auth } = await searchParams;
  return auth === "failed" ? (
    <Alert tone="danger" className="text-start">
      {text}
    </Alert>
  ) : null;
}

/** Public landing: what the product does, and one way in. */
export default async function Home({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string }>;
  searchParams: Promise<{ auth?: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("home");
  const signIn = locale === "en" ? "/api/auth/login?returnTo=/en/dashboard" : "/api/auth/login?returnTo=/dashboard";
  const steps = (["step0", "step1", "step2"] as const).map((key) => ({
    label: t(`workflow.${key}.label`),
    description: t(`workflow.${key}.description`),
  }));
  return (
    <main id="main" className="landing">
      <PublicNav />
      <Workflow title={t("workflow.topic")} steps={steps}>
        <small>{t("workflow.topic")}</small>
        <h1>
          {t("workflow.line")} <span>{t("workflow.accent")}</span>
        </h1>
        <p>{t("workflow.description")}</p>
        <Suspense>
          <SignInFailed searchParams={searchParams} text={t("signInFailed")} />
        </Suspense>
        <a className="enter" href={signIn}>
          {t("start")}
          <ArrowLeft aria-hidden size={20} />
        </a>
      </Workflow>
      <section className="connections" id="connections" aria-labelledby="connections-title">
        <h2 id="connections-title">
          <Link2 aria-hidden className="me-2 inline-block size-4 shrink-0 align-[-0.15em] text-muted" />
          <small>{t("workflow.connections")}</small>
          {t("workflow.heading")}
        </h2>
        <ol>
          <li>
            <span>
              <BriefcaseBusiness size={22} aria-hidden />
            </span>
            <div>
              <h3>{t("workflow.name0")}</h3>
              <p>{t("workflow.text0")}</p>
            </div>
          </li>
          <li>
            <span>
              <FilePenLine size={22} aria-hidden />
            </span>
            <div>
              <h3>{t("workflow.name1")}</h3>
              <p>{t("workflow.text1")}</p>
            </div>
          </li>
          <li>
            <span>
              <Gift size={22} aria-hidden />
            </span>
            <div>
              <h3>{t("workflow.name2")}</h3>
              <p>{t("workflow.text2")}</p>
            </div>
          </li>
        </ol>
      </section>
      <GuideArt locale={locale === "fa" ? "fa" : "en"} />
      <section className="finish">
        <h2>
          <CircleCheck aria-hidden className="me-2 inline-block size-4 shrink-0 align-[-0.15em] text-muted" />
          {t("workflow.finish")}
        </h2>
        <a className="enter" href={signIn}>
          {t("workflow.open")}
          <ArrowLeft aria-hidden size={20} />
        </a>
      </section>
    </main>
  );
}
