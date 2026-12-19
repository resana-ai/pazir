import { getTranslations } from "next-intl/server";
import { ActionButton } from "@/components/action-kit";
import { giveConsent } from "@/lib/actions";
import { requireMe } from "@/lib/steps";

type Props = { params: Promise<{ locale: string }> };

export default async function ConsentPage({ params }: Props) {
  const { locale } = await params;
  const me = await requireMe(locale, { consentPage: true });
  const t = await getTranslations("consent");
  const common = await getTranslations("common");
  const points = t.raw("points") as string[];
  const version = typeof me.consent.version === "string" ? me.consent.version : "2026-10";
  return (
    <article className="grid gap-4">
      <h1 className="text-xl font-bold">{t("title")}</h1>
      <p className="text-sm leading-7">{t("body", { company: me.company })}</p>
      <ul className="grid list-inside list-disc gap-2 text-sm leading-6 text-muted">
        {points.map((point) => (
          <li key={point}>{point}</li>
        ))}
      </ul>
      {me.consent_required ? (
        <ActionButton
          action={giveConsent.bind(null, version)}
          label={t("accept")}
          success={common("saved")}
          then="/"
          block
        />
      ) : null}
    </article>
  );
}
