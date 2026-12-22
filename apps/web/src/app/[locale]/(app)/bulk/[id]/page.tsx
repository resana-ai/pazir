import { Alert } from "@resana/ui/alert";
import { Badge, type BadgeTone } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { localizeDigits } from "@resana/ui/format";
import { PageHeader } from "@resana/ui/page-header";
import { ProgressRing } from "@resana/ui/progress";
import { SkeletonCards } from "@resana/ui/skeleton";
import { Stat } from "@resana/ui/stat";
import { Steps } from "@resana/ui/steps";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import { Users } from "lucide-react";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { AutoRefresh } from "@/components/auto-refresh";
import { ConfirmBulk } from "@/components/bulk-forms";
import { crumbLink } from "@/components/crumbs";
import { confirmBulkSend } from "@/lib/actions";
import { Day } from "@/components/day";
import { Link } from "@/i18n/navigation";
import { api } from "@/lib/api/client";
import { bulkProgress, bulkStep, recipients } from "@/lib/bulk";
import { load } from "@/lib/data";

type Props = { params: Promise<{ locale: string; id: string }> };

const RESULT_TONE: Record<string, BadgeTone> = { sent: "success", skipped: "neutral", failed: "danger" };

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "bulk" });
  return { title: t("statusTitle") };
}

/** `/bulk/[batch_id]`: the previewed list, HR's confirmation, then each contract's result. */
async function Batch({ id }: { id: string }) {
  const t = await getTranslations("bulk");
  const kinds = await getTranslations("status.employment");
  const locale = (await getLocale()) as "fa" | "en";
  const batch = await load(
    (await api()).GET("/v1/contracts/bulk-send/{batch_id}", { params: { path: { batch_id: id } } }),
  );
  const rows = recipients(batch);
  const progress = bulkProgress(batch);
  const n = (value: number) => localizeDigits(value, locale);
  const describe = (code: string) => (t.has(`errors.${code}`) ? t(`errors.${code}`) : code);
  const done = t("progressText", {
    done: n(progress.sent + progress.failed + progress.skipped),
    total: n(progress.total),
  });
  return (
    <div className="grid gap-6">
      <Card>
        <CardContent className="grid gap-5 pt-6">
          <Steps
            locale={locale}
            current={bulkStep(batch.status)}
            steps={[
              { id: "preview", label: t("steps.preview") },
              { id: "confirm", label: t("steps.confirm") },
              { id: "send", label: t("steps.send") },
            ]}
          />
          {batch.status === "previewed" ? (
            <Alert
              tone="info"
              title={t("checkList")}
              action={
                progress.ready > 0 ? (
                  <ConfirmBulk
                    confirm={confirmBulkSend.bind(null, batch.id, batch.preview_sha256)}
                    count={progress.ready}
                  />
                ) : null
              }
            >
              {progress.ready > 0 ? t("checkListBody", { blocked: progress.blocked }) : t("nothingToSend")}
              <Button variant="outline" size="sm" className="mt-3" asChild>
                <Link href={{ pathname: "/bulk", query: { preview: batch.id } }}>{t("editSelection")}</Link>
              </Button>
            </Alert>
          ) : (
            // the ring, unlike the bar, carries its name for screen readers
            <div className="flex items-center gap-3">
              <ProgressRing value={progress.percent} label={`${t("progress")}: ${done}`} />
              <p className="grid gap-0.5 text-sm">
                <span className="font-medium">{t("progress")}</span>
                <span className="tabular text-muted">{done}</span>
              </p>
            </div>
          )}
          {batch.status === "queued" ? <AutoRefresh label={t("sending")} /> : null}
          <dl className="grid gap-x-6 gap-y-2 text-sm sm:grid-cols-[auto_1fr]">
            <dt className="text-muted">{t("created")}</dt>
            <dd>
              <Day value={batch.created_at} withTime />
            </dd>
            {batch.confirmed_at ? (
              <>
                <dt className="text-muted">{t("confirmed")}</dt>
                <dd>
                  <Day value={batch.confirmed_at} withTime />
                </dd>
              </>
            ) : null}
            <dt className="text-muted">{t("channels")}</dt>
            <dd>{batch.channels.map((c) => (t.has(c) ? t(c) : c)).join("، ")}</dd>
            <dt className="text-muted">{t("deadline")}</dt>
            <dd>{batch.signing_deadline ? <Day value={batch.signing_deadline} /> : t("deadlineDefault")}</dd>
            {batch.message ? (
              <>
                <dt className="text-muted">{t("message")}</dt>
                <dd>{batch.message}</dd>
              </>
            ) : null}
          </dl>
        </CardContent>
      </Card>
      <div className="grid gap-4 sm:grid-cols-3">
        {batch.status === "previewed" ? (
          <>
            <Stat label={t("total")} value={n(progress.total)} />
            <Stat label={t("willSend")} value={n(progress.ready)} />
            <Stat label={t("blockedCount")} value={n(progress.blocked)} goodWhen="down" />
          </>
        ) : (
          <>
            <Stat label={t("result.sent")} value={n(progress.sent)} />
            <Stat label={t("result.failed")} value={n(progress.failed)} goodWhen="down" />
            <Stat label={t("result.skipped")} value={n(progress.skipped)} goodWhen="down" />
          </>
        )}
      </div>
      <Card>
        <CardHeader>
          <CardTitle icon={<Users aria-hidden />}>{t("recipients")}</CardTitle>
        </CardHeader>
        <CardContent className="pt-0">
          <Table>
            <THead>
              <TR>
                <TH>{t("name")}</TH>
                <TH>{t("kind")}</TH>
                <TH>{t("startDate")}</TH>
                <TH>{t("mobile")}</TH>
                <TH>{batch.status === "previewed" ? t("check") : t("resultColumn")}</TH>
              </TR>
            </THead>
            <TBody>
              {rows.map((row) => (
                <TR key={row.contractId}>
                  <TD className="font-medium">
                    {row.newHireId ? (
                      <Link href={`/new-hires/${row.newHireId}/contract`} className="text-accent hover:underline">
                        {row.name}
                      </Link>
                    ) : (
                      row.name
                    )}
                  </TD>
                  <TD>{kinds.has(row.kind) ? kinds(row.kind) : row.kind}</TD>
                  <TD>
                    <Day value={row.startDate} />
                  </TD>
                  <TD className="num-latin" dir="ltr">
                    {row.mobile ?? "—"}
                  </TD>
                  <TD>
                    <div className="grid gap-1">
                      {row.result ? (
                        <Badge tone={RESULT_TONE[row.result]} dot className="justify-self-start">
                          {t(`result.${row.result}`)}
                        </Badge>
                      ) : batch.status === "previewed" && row.errors.length === 0 ? (
                        <Badge tone="success" dot className="justify-self-start">
                          {t("readyToSend")}
                        </Badge>
                      ) : null}
                      {row.error ? <span className="text-xs text-danger-fg">{describe(row.error)}</span> : null}
                      {row.errors.length ? (
                        <ul className="grid gap-0.5 text-xs text-warning-fg">
                          {row.errors.map((code) => (
                            <li key={code}>{describe(code)}</li>
                          ))}
                        </ul>
                      ) : null}
                    </div>
                  </TD>
                </TR>
              ))}
            </TBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}

export default async function BulkBatchPage({ params }: Props) {
  const { locale, id } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("bulk");
  const nav = await getTranslations("shell");
  return (
    <>
      <PageHeader
        title={t("statusTitle")}
        description={t("statusDescription")}
        renderLink={crumbLink}
        breadcrumbs={[
          { label: nav("newHires"), href: "/new-hires" },
          { label: t("title"), href: "/bulk" },
          { label: t("statusTitle") },
        ]}
      />
      <Suspense fallback={<SkeletonCards count={3} label={t("loading")} />}>
        <Batch id={id} />
      </Suspense>
    </>
  );
}
