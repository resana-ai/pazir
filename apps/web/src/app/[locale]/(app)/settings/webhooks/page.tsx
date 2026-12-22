import { Alert } from "@resana/ui/alert";
import { Badge } from "@resana/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@resana/ui/card";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import { Webhook } from "lucide-react";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { Day } from "@/components/day";
import { api } from "@/lib/api/client";
import { loadIfAllowed } from "@/lib/data";

type Props = { params: Promise<{ locale: string }> };

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "settings" });
  return { title: t("webhooks") };
}

/** Subscriptions to Pazira's public events (owners and admins only). */
export default async function WebhookSettingsPage({ params }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("settings");
  const errors = await getTranslations("errors");
  const webhooks = await loadIfAllowed((await api()).GET("/v1/webhooks"));
  if (!webhooks) return <Alert tone="info">{errors("forbidden")}</Alert>;
  return (
    <Card>
      <CardHeader>
        <CardTitle icon={<Webhook aria-hidden />}>{t("webhooks")}</CardTitle>
        <CardDescription>{t("webhooksHint")}</CardDescription>
      </CardHeader>
      <CardContent>
        {webhooks.items.length === 0 ? (
          <p className="text-sm text-muted">{t("webhooksEmpty")}</p>
        ) : (
          <Table>
            <THead>
              <TR>
                <TH>{t("webhookUrl")}</TH>
                <TH>{t("webhookEvents")}</TH>
                <TH>{t("webhookSince")}</TH>
              </TR>
            </THead>
            <TBody>
              {webhooks.items.map((hook) => (
                <TR key={hook.id}>
                  <TD className="num-latin break-all" dir="ltr">
                    {hook.url}
                    {hook.active ? null : (
                      <Badge tone="warning" className="ms-2">
                        {t("inactive")}
                      </Badge>
                    )}
                  </TD>
                  <TD>
                    <div className="flex flex-wrap gap-1.5" dir="ltr">
                      {hook.events.map((event) => (
                        <Badge key={event} tone="outline" className="num-latin">
                          {event}
                        </Badge>
                      ))}
                    </div>
                  </TD>
                  <TD>
                    <Day value={hook.created_at} />
                  </TD>
                </TR>
              ))}
            </TBody>
          </Table>
        )}
      </CardContent>
    </Card>
  );
}
