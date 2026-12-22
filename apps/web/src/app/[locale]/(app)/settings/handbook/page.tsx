import { getTranslations, setRequestLocale } from "next-intl/server";
import { type Article, Handbook } from "@/components/handbook";
import { api } from "@/lib/api/client";
import { load } from "@/lib/data";

type Props = { params: Promise<{ locale: string }> };

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "handbook" });
  return { title: t("title") };
}

export default async function HandbookPage({ params }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const data = await load((await api()).GET("/v1/knowledge"));
  return <Handbook articles={((data as { items?: Article[] }).items ?? []) as Article[]} />;
}
