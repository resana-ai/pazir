import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { BASE_PATH } from "@/lib/constants";

type Props = { params: Promise<{ locale: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "accessGuide" });
  return { title: t("title") };
}

export default async function PortalAccessGuide({ params }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("accessGuide");
  const fa = locale === "fa";
  return (
    <main id="main" className="mx-auto grid max-w-xl gap-6 px-5 py-12">
      <h1 className="text-2xl font-semibold">{t("title")}</h1>
      <ol className="grid list-decimal gap-4 ps-5 leading-8">
        <li>{t("open")}</li>
        <li>{t("recovery")}</li>
        <li>{t("after")}</li>
      </ol>
      <a
        href={BASE_PATH + (fa ? "/en" : "") + "/help/portal"}
        hrefLang={fa ? "en" : "fa"}
        lang={fa ? "en" : "fa"}
        className="inline-flex min-h-11 items-center justify-self-start px-2 underline underline-offset-4"
        rel="noreferrer"
      >
        {fa ? "English" : "فارسی"}
      </a>
    </main>
  );
}
