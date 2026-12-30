import { Card, CardContent } from "@resana/ui/card";
import { formatDate, formatToman } from "@resana/ui/format";
import { getLocale, getTranslations } from "next-intl/server";
import { ActionButton } from "@/components/action-kit";
import { acceptOffer, declineOffer } from "@/lib/actions";
import { api } from "@/lib/api/client";
import { pageData } from "@/lib/api/page-data";
import { requireMe } from "@/lib/steps";

type Props = { params: Promise<{ locale: string }> };

export default async function OfferPage({ params }: Props) {
  const { locale } = await params;
  await requireMe(locale);
  const t = await getTranslations("offer");
  const lang = (await getLocale()) as "fa" | "en";
  const offer = pageData(await (await api()).GET("/v1/portal/offer"), "optional");
  if (!offer) return <p className="text-sm text-muted">{t("none")}</p>;
  const summary = offer.summary as Record<string, unknown>;
  const wage = (offer.compensation as { monthly_wage?: { amount: number } } | null)?.monthly_wage;
  return (
    <div className="grid gap-4">
      <h1 className="text-xl font-bold">{t("title")}</h1>
      <Card>
        <CardContent className="grid gap-3 pt-6 text-sm leading-7">
          {typeof summary.message === "string" ? <p>{summary.message}</p> : null}
          {typeof summary.position_title === "string" ? (
            <p className="font-semibold">{summary.position_title}</p>
          ) : null}
          {wage ? (
            <p>
              {t("wage")}: <strong>{formatToman(wage.amount, lang)}</strong>
            </p>
          ) : null}
          {offer.conditions.length ? (
            <div>
              <p className="text-muted">{t("conditions")}</p>
              <ul className="list-inside list-disc">
                {offer.conditions.map((c) => (
                  <li key={c}>{c}</li>
                ))}
              </ul>
            </div>
          ) : null}
          {offer.expires_at ? (
            <p className="text-xs text-muted">{t("expires", { date: formatDate(offer.expires_at, lang) })}</p>
          ) : null}
        </CardContent>
      </Card>
      {offer.status === "sent" ? (
        <div className="grid gap-2">
          <ActionButton action={acceptOffer} label={t("accept")} success={t("accepted")} then="/" block />
          <ActionButton
            action={declineOffer.bind(null, "")}
            label={t("decline")}
            success={t("declined")}
            then="/"
            variant="outline"
            block
          />
        </div>
      ) : null}
    </div>
  );
}
