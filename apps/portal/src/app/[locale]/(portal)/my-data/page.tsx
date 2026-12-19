import { getTranslations } from "next-intl/server";
import { DataRequest } from "@/components/small-steps";
import { requestMyData } from "@/lib/actions";
import { requireMe } from "@/lib/steps";

type Props = { params: Promise<{ locale: string }> };

export default async function MyDataPage({ params }: Props) {
  const { locale } = await params;
  await requireMe(locale, { consentPage: true });
  const t = await getTranslations("myData");
  return (
    <div className="grid gap-4">
      <h1 className="text-xl font-bold">{t("title")}</h1>
      <p className="text-sm leading-7 text-muted">{t("intro")}</p>
      <DataRequest request={requestMyData} />
    </div>
  );
}
