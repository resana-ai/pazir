"use client";

import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { localizeDigits } from "@resana/ui/format";
import { Stat } from "@resana/ui/stat";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import { FileDown, TriangleAlert } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { downloadText } from "@/lib/csv";
import { errorCsv, type ImportJob } from "@/lib/import";

/** The rejected rows as a CSV, to fix the file in a spreadsheet and check it again. */
export function ErrorFileButton({ job }: { job: Pick<ImportJob, "id" | "report"> }) {
  const t = useTranslations("import");
  const describe = (code: string) => (t.has(`errors.${code}`) ? t(`errors.${code}`) : code);
  return (
    <Button
      variant="outline"
      size="sm"
      onClick={() =>
        downloadText(
          `${t("errorFileName")}-${job.id}.csv`,
          errorCsv(job, [t("row"), t("name"), t("problems")], describe),
        )
      }
    >
      <FileDown aria-hidden /> {t("errorFile")}
    </Button>
  );
}

/**
 * The row-by-row report of a CSV import (dry run or real): totals, then every rejected row with
 * all of its reasons, and the same list as a CSV to fix the file in a spreadsheet.
 */
export function ImportReport({ job }: { job: ImportJob }) {
  const t = useTranslations("import");
  const locale = useLocale() as "fa" | "en";
  const n = (value: number) => localizeDigits(value, locale);
  const failed = job.report.filter((row) => !row.ok);
  return (
    <div className="grid gap-6">
      <div className="grid gap-4 sm:grid-cols-3">
        <Stat label={t("rows")} value={n(job.rows_total)} />
        <Stat label={job.dry_run ? t("ready") : t("imported")} value={n(job.rows_ok)} />
        <Stat label={t("withErrors")} value={n(job.rows_failed)} goodWhen="down" />
      </div>
      {failed.length === 0 ? (
        <Alert tone="success" title={t("noErrors")} />
      ) : (
        <Card>
          <CardHeader className="flex-row flex-wrap items-center justify-between gap-3">
            <CardTitle icon={<TriangleAlert aria-hidden />}>{t("problemRows", { count: failed.length })}</CardTitle>
            <ErrorFileButton job={job} />
          </CardHeader>
          <CardContent className="pt-0">
            <Table>
              <THead>
                <TR>
                  <TH>{t("row")}</TH>
                  <TH>{t("name")}</TH>
                  <TH>{t("problems")}</TH>
                </TR>
              </THead>
              <TBody>
                {failed.map((row) => (
                  <TR key={row.row}>
                    <TD className="tabular">{n(row.row)}</TD>
                    <TD className="font-medium">{row.name || "—"}</TD>
                    <TD>
                      <ul className="grid gap-1 text-sm text-danger-fg">
                        {row.errors.map((code) => (
                          <li key={code}>{t.has(`errors.${code}`) ? t(`errors.${code}`) : code}</li>
                        ))}
                      </ul>
                    </TD>
                  </TR>
                ))}
              </TBody>
            </Table>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
