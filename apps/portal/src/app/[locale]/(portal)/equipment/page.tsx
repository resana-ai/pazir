import { Badge } from "@resana/ui/badge";
import { Card, CardContent } from "@resana/ui/card";
import { getTranslations } from "next-intl/server";
import { AcknowledgeItem } from "@/components/small-steps";
import { acknowledgeEquipment } from "@/lib/actions";
import { api } from "@/lib/api/client";
import { pageData } from "@/lib/api/page-data";
import { requireMe } from "@/lib/steps";

type Props = { params: Promise<{ locale: string }> };

export default async function EquipmentPage({ params }: Props) {
  const { locale } = await params;
  await requireMe(locale);
  const t = await getTranslations("equipment");
  const data = pageData(await (await api()).GET("/v1/portal/equipment"));
  const items = data.items ?? [];
  return (
    <div className="grid gap-4">
      <h1 className="text-xl font-bold">{t("title")}</h1>
      {items.length === 0 ? <p className="text-sm text-muted">{t("none")}</p> : null}
      {items.map((item) => (
        <Card key={item.id}>
          <CardContent className="grid gap-3 pt-6">
            <p className="flex items-center justify-between gap-2 font-medium">
              {item.description}
              {item.acknowledged_at ? <Badge tone="success">{t("acknowledged")}</Badge> : null}
            </p>
            {item.serial_no ? (
              <p className="num-latin text-xs text-muted" dir="ltr">
                {item.serial_no}
              </p>
            ) : null}
            {item.status === "handed_over" && !item.acknowledged_at ? (
              <AcknowledgeItem itemId={item.id} acknowledge={acknowledgeEquipment.bind(null, item.id)} />
            ) : null}
          </CardContent>
        </Card>
      ))}
    </div>
  );
}
