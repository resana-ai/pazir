import { Alert } from "@resana/ui/alert";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@resana/ui/card";
import { Steps } from "@resana/ui/steps";
import { FileDown } from "lucide-react";
import { getLocale, getTranslations } from "next-intl/server";
import { ActionButton } from "@/components/action-button";
import { Day } from "@/components/day";
import { ContractForm } from "@/components/record-forms";
import { StatusBadge } from "@/components/status";
import { approveContract, contractPdf, createContract, remindContract, sendContract } from "@/lib/actions";
import { api } from "@/lib/api/client";
import { everyPage } from "@/lib/pages";
import { load } from "@/lib/data";

type Props = { params: Promise<{ locale: string; id: string }> };

const FLOW = ["draft", "approved", "sent", "employee_signed", "completed"] as const;

export default async function ContractTab({ params }: Props) {
  const { id } = await params;
  const t = await getTranslations("hire.contract");
  const kinds = await getTranslations("status.employment");
  const locale = (await getLocale()) as "fa" | "en";
  const client = await api();
  const contracts = await everyPage((cursor) =>
    load(client.GET("/v1/contracts", { params: { query: { new_hire_id: id, limit: 100, cursor } } })),
  );
  const live = contracts.find((c) => !["voided", "superseded", "declined"].includes(c.status));
  if (!live) {
    const [base, own] = await Promise.all([
      load(client.GET("/v1/base-templates")),
      load(client.GET("/v1/contract-templates")),
    ]);
    const versions = [...own.items, ...base.items].flatMap((template) =>
      template.versions
        .filter((v) => v.status === "approved")
        .map((v) => ({ value: v.id, label: `${template.name} — ${v.title}` })),
    );
    return (
      <Card>
        <CardHeader>
          <CardTitle>{t("none")}</CardTitle>
          <CardDescription>{t("noneBody")}</CardDescription>
        </CardHeader>
        <CardContent>
          <ContractForm action={createContract.bind(null, id)} versions={versions} />
        </CardContent>
      </Card>
    );
  }
  const step = Math.max(0, FLOW.indexOf(live.status as (typeof FLOW)[number]));
  const warnings = live.validation.filter((v) => v.severity !== "ok");
  return (
    <div className="grid gap-6">
      <Card>
        <CardHeader className="flex-row flex-wrap items-center justify-between gap-3">
          <CardTitle className="flex items-center gap-2">
            {kinds.has(live.contract_kind) ? kinds(live.contract_kind) : live.contract_kind}
            <StatusBadge kind="contract" value={live.status} />
          </CardTitle>
          <div className="flex flex-wrap gap-2">
            {live.status === "draft" ? (
              <ActionButton
                action={approveContract.bind(null, live.id)}
                label={t("approve")}
                success={t("approved")}
                variant="product"
              />
            ) : null}
            {live.status === "approved" ? (
              <ActionButton
                action={sendContract.bind(null, live.id)}
                label={t("send")}
                success={t("sent")}
                variant="product"
              />
            ) : null}
            {live.status === "sent" ? (
              <ActionButton action={remindContract.bind(null, live.id)} label={t("remind")} success={t("reminded")} />
            ) : null}
            <ActionButton
              action={contractPdf.bind(null, live.id)}
              label={t("pdf")}
              success={t("pdf")}
              icon={<FileDown aria-hidden />}
              variant="ghost"
              openUrl
            />
          </div>
        </CardHeader>
        <CardContent className="grid gap-6">
          <Steps
            locale={locale}
            current={live.status === "completed" ? FLOW.length : step}
            steps={FLOW.map((s) => ({ id: s, label: t(`steps.${s}`) }))}
          />
          <dl className="grid gap-x-6 gap-y-3 text-sm sm:grid-cols-[auto_1fr]">
            <dt className="text-muted">{t("term")}</dt>
            <dd>
              {live.term.start || live.term.end ? (
                <>
                  <Day value={live.term.start} /> — {live.term.end ? <Day value={live.term.end} /> : t("openEnded")}
                </>
              ) : (
                "—"
              )}
            </dd>
            <dt className="text-muted">{t("deadline")}</dt>
            <dd>
              <Day value={live.signing_deadline} />
            </dd>
            {live.document_sha256 ? (
              <>
                <dt className="text-muted">{t("hash")}</dt>
                <dd className="num-latin break-all text-xs" dir="ltr">
                  {live.document_sha256}
                </dd>
              </>
            ) : null}
          </dl>
          {warnings.length ? (
            <Alert tone="warning" title={t("validation")}>
              <ul className="list-inside list-disc">
                {warnings.map((w, index) => (
                  <li key={`${String(w.code)}-${index}`}>{String(w.message_fa ?? w.message ?? w.code)}</li>
                ))}
              </ul>
            </Alert>
          ) : null}
        </CardContent>
      </Card>
      {live.body_html ? (
        <Card>
          <CardContent className="pt-6">
            {/* rendered by the API from an approved template; variables are escaped there */}
            <article
              className="prose-contract max-h-[32rem] overflow-y-auto text-sm leading-7"
              dangerouslySetInnerHTML={{ __html: live.body_html }}
            />
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}
