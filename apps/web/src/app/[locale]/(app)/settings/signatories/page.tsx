import { Alert } from "@resana/ui/alert";
import { Badge } from "@resana/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@resana/ui/card";
import { formatDate, localizeDigits } from "@resana/ui/format";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import { Signature } from "lucide-react";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { api } from "@/lib/api/client";
import { load } from "@/lib/data";

type Props = { params: Promise<{ locale: string }> };

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "settings" });
  return { title: t("signatories") };
}

export default async function SignatoriesSettingsPage({ params }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("settings");
  const lang = (await getLocale()) as "fa" | "en";
  const signatories = await load((await api()).GET("/v1/settings/signatories"));
  return (
    <Card>
      <CardHeader>
        <CardTitle icon={<Signature aria-hidden />}>{t("signatories")}</CardTitle>
        <CardDescription>{t("signatoriesHint")}</CardDescription>
      </CardHeader>
      <CardContent>
        {signatories.items.length === 0 ? (
          <Alert tone="warning">{t("signatoriesEmpty")}</Alert>
        ) : (
          <Table>
            <THead>
              <TR>
                <TH>{t("signatory")}</TH>
                <TH>{t("signatoryTitle")}</TH>
                <TH>{t("signOrder")}</TH>
                <TH>{t("validity")}</TH>
              </TR>
            </THead>
            <TBody>
              {signatories.items.map((s) => (
                <TR key={s.id}>
                  <TD className="font-medium">{s.name}</TD>
                  <TD>{s.title}</TD>
                  <TD className="tabular">{localizeDigits(s.sign_order, lang)}</TD>
                  <TD>
                    <div className="flex flex-wrap gap-1.5">
                      {s.valid_until ? (
                        <Badge tone="outline">{t("validUntil", { date: formatDate(s.valid_until, lang) })}</Badge>
                      ) : (
                        <Badge tone="outline">{t("noExpiry")}</Badge>
                      )}
                      {s.active ? null : <Badge tone="warning">{t("inactive")}</Badge>}
                    </div>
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
