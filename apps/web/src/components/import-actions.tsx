"use client";

import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { Card, CardContent } from "@resana/ui/card";
import { FileDrop } from "@resana/ui/file-drop";
import { localizeDigits } from "@resana/ui/format";
import { todayIsoInTehran } from "@resana/ui/jalali";
import { Steps } from "@resana/ui/steps";
import { toast } from "@resana/ui/toast";
import { FileSpreadsheet, Send } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useState, useTransition } from "react";
import { useRouter } from "@/i18n/navigation";
import type { ActionResult } from "@/lib/action-result";
import { downloadText } from "@/lib/csv";
import { IMPORT_ACCEPT, IMPORT_MAX_BYTES, type ImportJob, sampleCsv } from "@/lib/import";
import { ConfirmButton } from "./action-button";
import { ImportReport } from "./import-report";

/**
 * Choose a CSV, check it (a dry run: every row validated, nothing saved), then import the same
 * file: the valid rows become drafts and the result page lists them.
 */
export function ImportWizard({ importFile }: { importFile: (form: FormData) => Promise<ActionResult> }) {
  const t = useTranslations("import");
  const common = useTranslations("common");
  const locale = useLocale() as "fa" | "en";
  const router = useRouter();
  const [file, setFile] = useState<File | null>(null);
  const [job, setJob] = useState<ImportJob | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [pending, start] = useTransition();

  const choose = (next: File | null) => {
    setFile(next);
    setJob(null);
    setProblem(null);
  };

  const run = (dryRun: boolean) =>
    start(async () => {
      if (!file) return;
      const form = new FormData();
      form.set("file", file);
      form.set("dry_run", String(dryRun));
      form.set("idempotency_key", crypto.randomUUID());
      const result = await importFile(form);
      const report = result.data as ImportJob | undefined;
      if (!result.ok || !report) {
        setProblem(result.message ?? common("unknownError"));
        return;
      }
      setProblem(null);
      if (dryRun) {
        setJob(report);
        return;
      }
      toast({ title: t("created", { count: report.rows_ok }), tone: "success" });
      router.push(`/new-hires/import/${report.id}`);
    });

  const step = !file ? 0 : !job ? 1 : 2;
  return (
    <div className="grid gap-6">
      <Card>
        <CardContent className="grid gap-6 pt-6">
          <Steps
            locale={locale}
            current={step}
            steps={[
              { id: "choose", label: t("steps.choose") },
              { id: "check", label: t("steps.check") },
              { id: "import", label: t("steps.import") },
            ]}
          />
          <FileDrop
            accept={IMPORT_ACCEPT}
            maxBytes={IMPORT_MAX_BYTES}
            value={file}
            onChange={choose}
            onReject={(reason) => setProblem(reason === "size" ? t("tooBig") : t("wrongType"))}
            label={t("file")}
            hint={t("fileHint")}
            disabled={pending}
          />
          {problem ? (
            <Alert tone="danger" role="alert">
              {problem}
            </Alert>
          ) : null}
          <div className="flex flex-wrap items-center gap-2">
            {!job ? (
              <Button onClick={() => run(true)} disabled={!file} loading={pending}>
                {t("check")}
              </Button>
            ) : null}
            <Button
              variant="ghost"
              onClick={() => downloadText(t("sampleFileName"), sampleCsv(locale, todayIsoInTehran()))}
            >
              <FileSpreadsheet aria-hidden /> {t("sample")}
            </Button>
          </div>
        </CardContent>
      </Card>
      <p aria-live="polite" className="sr-only">
        {job
          ? t("summary", {
              total: localizeDigits(job.rows_total, locale),
              ok: localizeDigits(job.rows_ok, locale),
              failed: localizeDigits(job.rows_failed, locale),
            })
          : ""}
      </p>
      {job ? (
        <>
          <ImportReport job={job} />
          {job.rows_ok > 0 ? (
            <div className="flex flex-wrap items-center justify-end gap-3">
              <p className="text-sm text-muted">{t("importNote")}</p>
              <Button variant="product" onClick={() => run(false)} loading={pending}>
                {t("importRows", { count: job.rows_ok })}
              </Button>
            </div>
          ) : (
            <Alert tone="warning">{t("nothingToImport")}</Alert>
          )}
        </>
      ) : null}
    </div>
  );
}

/**
 * Portal invitations for everyone an import created (each gets an SMS and an email); the page
 * binds the action to their ids.
 */
export function InviteImported({ invite, count }: { invite: () => Promise<ActionResult>; count: number }) {
  const t = useTranslations("import");
  const locale = useLocale() as "fa" | "en";
  const n = (value: number) => localizeDigits(value, locale);
  const outcome = (result: ActionResult) => {
    const results = Array.isArray(result.data?.results) ? (result.data.results as { ok: boolean }[]) : [];
    const failed = results.filter((r) => !r.ok).length;
    return failed ? t("invitedSome", { ok: n(results.length - failed), failed: n(failed) }) : t("invited");
  };
  return (
    <ConfirmButton
      action={invite}
      label={t("inviteAll")}
      title={t("inviteTitle", { count })}
      description={t("inviteBody")}
      success={outcome}
      icon={<Send aria-hidden />}
      variant="product"
    />
  );
}
