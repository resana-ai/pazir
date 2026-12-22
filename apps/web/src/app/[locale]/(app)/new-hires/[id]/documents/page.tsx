import { Alert } from "@resana/ui/alert";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import { Eye, Landmark, ShieldCheck, UserRound } from "lucide-react";
import { getLocale, getTranslations } from "next-intl/server";
import { ActionButton, ReasonButton } from "@/components/action-button";
import { StatusBadge } from "@/components/status";
import { documentLink, reviewDocument, waiveDocument } from "@/lib/actions";
import { api } from "@/lib/api/client";
import { loadIfAllowed } from "@/lib/data";
import { getMe, roles } from "@/lib/session";

type Props = { params: Promise<{ locale: string; id: string }> };

export default async function DocumentsTab({ params }: Props) {
  const { id } = await params;
  const t = await getTranslations("hire.documents");
  const locale = (await getLocale()) as "fa" | "en";
  const client = await api();
  const path = { params: { path: { new_hire_id: id } } };
  const me = await getMe();
  const role = me ? roles(me) : { hr: false, reader: false };
  const [documents, personal, bank] = await Promise.all([
    loadIfAllowed(client.GET("/v1/new-hires/{new_hire_id}/documents", path)),
    loadIfAllowed(client.GET("/v1/new-hires/{new_hire_id}/personal-info", path)),
    loadIfAllowed(client.GET("/v1/new-hires/{new_hire_id}/bank-account", path)),
  ]);
  if (!documents) {
    const errors = await getTranslations("errors");
    return <Alert tone="info">{errors("forbidden")}</Alert>;
  }
  return (
    <div className="grid gap-6">
      <Alert tone="info" title={t("sensitiveNote")}>
        <ShieldCheck aria-hidden className="hidden" />
      </Alert>
      <Card>
        <CardContent className="pt-2">
          {documents.items.length === 0 ? (
            <p className="py-6 text-sm text-muted">{t("empty")}</p>
          ) : (
            <Table>
              <THead>
                <TR>
                  <TH>{t("kind")}</TH>
                  <TH>{t("status")}</TH>
                  <TH>{t("why")}</TH>
                  <TH>
                    <span className="sr-only">{t("view")}</span>
                  </TH>
                </TR>
              </THead>
              <TBody>
                {documents.items.map((doc) => (
                  <TR key={doc.id}>
                    <TD className="font-medium">{locale === "en" ? doc.title_en : doc.title_fa}</TD>
                    <TD>
                      <StatusBadge kind="document" value={doc.status} />
                      {doc.reject_reason ? <p className="mt-1 text-xs text-danger-fg">{doc.reject_reason}</p> : null}
                    </TD>
                    <TD className="max-w-xs text-xs text-muted">{doc.justification}</TD>
                    <TD>
                      <div className="flex flex-wrap justify-end gap-1.5">
                        {role.reader && doc.has_file ? (
                          <ActionButton
                            action={documentLink.bind(null, doc.id)}
                            label={t("view")}
                            success={t("linkOpened")}
                            icon={<Eye aria-hidden />}
                            variant="ghost"
                            openUrl
                          />
                        ) : null}
                        {role.reader && doc.status === "uploaded" ? (
                          <>
                            <ActionButton
                              action={reviewDocument.bind(null, doc.id, "accept", undefined)}
                              label={t("accept")}
                              success={t("accept")}
                              variant="product"
                            />
                            <ReasonButton
                              action={reviewDocument.bind(null, doc.id, "reject")}
                              label={t("reject")}
                              title={t("rejectTitle")}
                              success={t("reject")}
                              minLength={3}
                            />
                          </>
                        ) : null}
                        {role.hr && ["requested", "rejected"].includes(doc.status) ? (
                          <ReasonButton
                            action={waiveDocument.bind(null, doc.id)}
                            label={t("waive")}
                            title={t("waiveTitle")}
                            success={t("waive")}
                            variant="ghost"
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
      <div className="grid gap-6 md:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle icon={<UserRound aria-hidden />}>{t("personal")}</CardTitle>
          </CardHeader>
          <CardContent>
            {personal?.submitted && personal.fields ? (
              <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-2 text-sm">
                {Object.entries(personal.fields).map(([key, value]) => (
                  <div key={key} className="contents">
                    <dt className="text-muted">{key}</dt>
                    <dd className="num-latin">{String(value ?? "—")}</dd>
                  </div>
                ))}
              </dl>
            ) : (
              <p className="text-sm text-muted">{t("notSubmitted")}</p>
            )}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle icon={<Landmark aria-hidden />}>{t("bank")}</CardTitle>
          </CardHeader>
          <CardContent>
            {bank?.submitted ? (
              <p className="num-latin text-sm" dir="ltr">
                {bank.sheba_masked} {bank.bank_name ? `· ${bank.bank_name}` : ""}
              </p>
            ) : (
              <p className="text-sm text-muted">{t("notSubmitted")}</p>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
