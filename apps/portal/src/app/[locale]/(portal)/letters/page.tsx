import { getTranslations } from "next-intl/server";
import { type Letter, LetterCard } from "@/components/letter-card";
import { api } from "@/lib/api/client";
import { pageData } from "@/lib/api/page-data";
import { requireMe } from "@/lib/steps";

type Props = { params: Promise<{ locale: string }> };

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "letters" });
  return { title: t("title") };
}

/** Letters HR issued to me, newest first (also sent by email). */
export default async function LettersPage({ params }: Props) {
  const { locale } = await params;
  await requireMe(locale);
  const t = await getTranslations("letters");
  const data = pageData(await (await api()).GET("/v1/portal/letters"));
  const letters = ((data.items ?? []) as unknown as Letter[]).toSorted((a, b) =>
    (b.published_at ?? "").localeCompare(a.published_at ?? ""),
  );
  return (
    <div className="grid gap-4">
      <h1 className="text-xl font-bold">{t("title")}</h1>
      {letters.length === 0 ? <p className="text-sm text-muted">{t("empty")}</p> : null}
      {letters.map((letter) => (
        <LetterCard key={letter.id} letter={letter} />
      ))}
    </div>
  );
}
