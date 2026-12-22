import { getTranslations, setRequestLocale } from "next-intl/server";

import GuideArt from "@/components/guide-art";
import { ProductGuide } from "@/components/product-guide";
import { PublicNav } from "@/components/public-nav";

type GuideProps = { params: Promise<{ locale: string }> };

export async function generateMetadata({ params }: GuideProps) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "home.workflow" });
  return { title: t("docs") };
}

export default async function GuidePage({ params }: GuideProps) {
  const { locale } = await params;
  setRequestLocale(locale);
  return (
    <main id="main" className="landing">
      <PublicNav docs />
      <ProductGuide />
      <GuideArt locale={locale === "fa" ? "fa" : "en"} />
    </main>
  );
}
