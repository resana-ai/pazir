import { getTranslations } from "next-intl/server";
import { BankForm } from "@/components/step-forms";
import { saveBank } from "@/lib/actions";
import { api } from "@/lib/api/client";
import { pageData } from "@/lib/api/page-data";
import { requireMe } from "@/lib/steps";

type Props = { params: Promise<{ locale: string }> };

export default async function BankPage({ params }: Props) {
  const { locale } = await params;
  await requireMe(locale);
  const t = await getTranslations("bank");
  const data = pageData(await (await api()).GET("/v1/portal/bank-account"));
  return (
    <div className="grid gap-4">
      <h1 className="text-xl font-bold">{t("title")}</h1>
      <BankForm action={saveBank} current={data.submitted ? data.sheba_masked : null} />
    </div>
  );
}
