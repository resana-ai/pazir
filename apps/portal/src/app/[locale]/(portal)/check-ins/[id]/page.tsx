import { notFound } from "next/navigation";
import { getTranslations } from "next-intl/server";
import { CheckinForm, type Question } from "@/components/checkin-form";
import { answerCheckin } from "@/lib/actions";
import { api } from "@/lib/api/client";
import { pageData } from "@/lib/api/page-data";
import { requireMe } from "@/lib/steps";

type Props = { params: Promise<{ locale: string; id: string }> };

export default async function CheckinPage({ params }: Props) {
  const { locale, id } = await params;
  await requireMe(locale);
  const t = await getTranslations("checkins");
  const data = pageData(await (await api()).GET("/v1/portal/check-ins"));
  const checkin = (data.items ?? []).find((c) => c.id === id);
  if (!checkin) notFound();
  return (
    <div className="grid gap-4">
      <h1 className="text-xl font-bold">{t("title")}</h1>
      <p className="text-sm text-muted">{t("intro")}</p>
      {checkin.status === "open" ? (
        <CheckinForm
          questions={(checkin.questions ?? []) as unknown as Question[]}
          answer={answerCheckin.bind(null, checkin.id)}
        />
      ) : (
        <p className="text-sm">{t("closed")}</p>
      )}
    </div>
  );
}
