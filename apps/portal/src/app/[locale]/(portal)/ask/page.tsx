import { getTranslations } from "next-intl/server";
import { AskPazira } from "@/components/ask-pazira";
import { requireMe } from "@/lib/steps";

type Props = { params: Promise<{ locale: string }> };

export default async function AskPage({ params }: Props) {
  const { locale } = await params;
  await requireMe(locale, { consentPage: true });
  const t = await getTranslations("ask");
  return (
    <div className="grid gap-4">
      <div className="grid gap-1">
        <h1 className="text-xl font-bold">{t("title")}</h1>
        <p className="text-sm text-muted">{t("subtitle")}</p>
      </div>
      <AskPazira suggestions={[t("suggestion1"), t("suggestion2"), t("suggestion3")]} />
    </div>
  );
}
