import { Badge } from "@resana/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import { Plus } from "lucide-react";
import { getTranslations } from "next-intl/server";
import { ActionButton } from "@/components/action-button";
import { EquipmentForm } from "@/components/record-forms";
import { StatusBadge } from "@/components/status";
import { addEquipment, handOver } from "@/lib/actions";
import { api } from "@/lib/api/client";
import { loadIfAllowed } from "@/lib/data";

type Props = { params: Promise<{ locale: string; id: string }> };

export default async function EquipmentTab({ params }: Props) {
  const { id } = await params;
  const t = await getTranslations("hire.equipment");
  const kinds = await getTranslations("status.equipmentKind");
  const items = await loadIfAllowed(
    (await api()).GET("/v1/new-hires/{new_hire_id}/equipment", { params: { path: { new_hire_id: id } } }),
  );
  return (
    <div className="grid gap-6">
      <Card>
        <CardHeader>
          <CardTitle icon={<Plus aria-hidden />}>{t("add")}</CardTitle>
        </CardHeader>
        <CardContent>
          <EquipmentForm action={addEquipment.bind(null, id)} />
        </CardContent>
      </Card>
      <Card>
        <CardContent className="pt-2">
          {!items || items.items.length === 0 ? (
            <p className="py-6 text-sm text-muted">{t("empty")}</p>
          ) : (
            <Table>
              <THead>
                <TR>
                  <TH>{t("kind")}</TH>
                  <TH>{t("description")}</TH>
                  <TH>{t("serial")}</TH>
                  <TH>
                    <span className="sr-only">{t("handOver")}</span>
                  </TH>
                </TR>
              </THead>
              <TBody>
                {items.items.map((item) => (
                  <TR key={item.id}>
                    <TD>{kinds.has(item.kind) ? kinds(item.kind) : item.kind}</TD>
                    <TD>{item.description}</TD>
                    <TD className="num-latin" dir="ltr">
                      {item.serial_no ?? "—"}
                    </TD>
                    <TD>
                      <div className="flex flex-wrap items-center justify-end gap-2">
                        <StatusBadge kind="equipment" value={item.status} />
                        {item.acknowledged_at ? <Badge tone="success">{t("acknowledged")}</Badge> : null}
                        {item.status !== "handed_over" ? (
                          <ActionButton
                            action={handOver.bind(null, item.id)}
                            label={t("handOver")}
                            success={t("handedOver")}
                          />
                        ) : null}
                      </div>
                    </TD>
                  </TR>
                ))}
              </TBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
