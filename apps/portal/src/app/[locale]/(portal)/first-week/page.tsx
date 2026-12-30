import { Timeline } from "@resana/ui/timeline";
import { formatDateTime } from "@resana/ui/format";
import { getLocale, getTranslations } from "next-intl/server";
import { api } from "@/lib/api/client";
import { pageData } from "@/lib/api/page-data";
import { requireMe } from "@/lib/steps";

type Props = { params: Promise<{ locale: string }> };

interface AgendaItem {
  id: string;
  starts_at: string;
  title: string;
  place?: string | null;
  meeting_url?: string | null;
}

export default async function FirstWeekPage({ params }: Props) {
  const { locale } = await params;
  await requireMe(locale);
  const t = await getTranslations("firstWeek");
  const lang = (await getLocale()) as "fa" | "en";
  const data = pageData(await (await api()).GET("/v1/portal/first-week"));
  const items = (data.items ?? []) as unknown as AgendaItem[];
  return (
    <div className="grid gap-4">
      <h1 className="text-xl font-bold">{t("title")}</h1>
      {data.address ? <p className="text-sm text-muted">{t("address", { address: data.address })}</p> : null}
      {items.length === 0 ? (
        <p className="text-sm text-muted">{t("empty")}</p>
      ) : (
        <Timeline
          items={items.map((item) => ({
            id: item.id,
            title: item.title,
            description: item.meeting_url ? (
              <a href={item.meeting_url} className="text-accent underline" rel="noreferrer" target="_blank">
                {t("join")}
              </a>
            ) : (
              (item.place ?? undefined)
            ),
            time: formatDateTime(item.starts_at, lang),
            datetime: item.starts_at,
            tone: "product",
          }))}
        />
      )}
    </div>
  );
}
