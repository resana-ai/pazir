import { BarList } from "@resana/ui/chart";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { formatNumber, formatPercent, localizeDigits } from "@resana/ui/format";
import { Stat } from "@resana/ui/stat";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import { useLocale, useTranslations } from "next-intl";
import type { ReactNode } from "react";
import { Link } from "@/i18n/navigation";
import { counts, num, record, type ReportName, rows, str } from "@/lib/reports";
import { Day } from "./day";
import { StatusBadge } from "./status";

type Data = Record<string, unknown>;

function useFormat() {
  const locale = useLocale() as "fa" | "en";
  return {
    n: (value: unknown) => {
      const v = num(value);
      return v === null ? "—" : formatNumber(v, locale, { maximumFractionDigits: 1 });
    },
    pct: (value: unknown) => {
      const v = num(value);
      return v === null ? "—" : formatPercent(v, locale);
    },
    digits: (value: number) => localizeDigits(value, locale),
  };
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
      </CardHeader>
      <CardContent>{children}</CardContent>
    </Card>
  );
}

/** Counts by a status, as labelled bars (labels from `status.<kind>` when the key is known). */
function Breakdown({ title, value, kind }: { title: string; value: unknown; kind?: string }) {
  const t = useTranslations("reports");
  const labels = useTranslations("status");
  const { digits } = useFormat();
  const entries = counts(value);
  return (
    <Section title={title}>
      {entries.length === 0 ? (
        <p className="text-sm text-muted">{t("noData")}</p>
      ) : (
        <BarList
          caption={title}
          data={entries.map(([key, count]) => ({
            label: kind && labels.has(`${kind}.${key}`) ? labels(`${kind}.${key}`) : key,
            value: count,
            display: digits(count),
          }))}
        />
      )}
    </Section>
  );
}

function Empty() {
  const t = useTranslations("reports");
  return <p className="text-sm text-muted">{t("noData")}</p>;
}

function Overview({ data }: { data: Data }) {
  const t = useTranslations("reports");
  const { n, pct } = useFormat();
  return (
    <div className="grid gap-6">
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Stat label={t("startingThisWeek")} value={n(data.starting_this_week)} />
        <Stat label={t("dayOneReady")} value={pct(data.day_one_ready_ratio)} />
        <Stat label={t("medianDays")} value={n(data.median_days_to_signed_contract)} goodWhen="down" />
        <Stat label={t("withdrawn")} value={n(data.withdrawn)} goodWhen="down" />
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <Breakdown title={t("byStatus")} value={data.by_status} kind="newHire" />
        <Breakdown title={t("byReadiness")} value={data.by_readiness} kind="readiness" />
      </div>
    </div>
  );
}

function Readiness({ data }: { data: Data }) {
  const t = useTranslations("reports");
  const { n } = useFormat();
  const list = rows(data.rows);
  const tally = record(data.counts);
  return (
    <div className="grid gap-6">
      <div className="grid gap-4 sm:grid-cols-3">
        <Stat label={t("readinessCount.ready")} value={n(tally.ready ?? 0)} />
        <Stat label={t("readinessCount.at_risk")} value={n(tally.at_risk ?? 0)} goodWhen="down" />
        <Stat label={t("readinessCount.blocked")} value={n(tally.blocked ?? 0)} goodWhen="down" />
      </div>
      <Section title={t("readiness")}>
        {list.length === 0 ? (
          <Empty />
        ) : (
          <Table>
            <THead>
              <TR>
                <TH>{t("person")}</TH>
                <TH>{t("startDate")}</TH>
                <TH>{t("readinessColumn")}</TH>
                <TH>{t("gaps")}</TH>
              </TR>
            </THead>
            <TBody>
              {list.map((row) => (
                <TR key={str(row.new_hire_id)}>
                  <TD>
                    <Link
                      href={`/new-hires/${str(row.new_hire_id)}`}
                      className="font-medium text-accent hover:underline"
                    >
                      {str(row.name_fa)}
                    </Link>
                    <p className="text-xs text-muted">{str(row.position_title)}</p>
                  </TD>
                  <TD>
                    <Day value={str(row.start_date)} />
                  </TD>
                  <TD>
                    <StatusBadge kind="readiness" value={str(row.readiness)} />
                  </TD>
                  <TD>
                    <ul className="grid gap-0.5 text-xs text-muted">
                      {(Array.isArray(row.gaps) ? row.gaps : []).map((code) => (
                        <li key={String(code)}>
                          {t.has(`gap.${String(code)}`) ? t(`gap.${String(code)}`) : String(code)}
                        </li>
                      ))}
                    </ul>
                  </TD>
                </TR>
              ))}
            </TBody>
          </Table>
        )}
      </Section>
    </div>
  );
}

function Tasks({ data }: { data: Data }) {
  const t = useTranslations("reports");
  const roles = useTranslations("status.role");
  const { n, pct } = useFormat();
  const list = rows(data.rows);
  return (
    <div className="grid gap-6">
      <div className="grid gap-4 sm:grid-cols-3">
        <Stat label={t("onTime")} value={pct(data.on_time_ratio)} />
      </div>
      <Section title={t("byTeam")}>
        {list.length === 0 ? (
          <Empty />
        ) : (
          <Table>
            <THead>
              <TR>
                <TH>{t("department")}</TH>
                <TH>{t("owner")}</TH>
                <TH>{t("total")}</TH>
                <TH>{t("done")}</TH>
                <TH>{t("overdue")}</TH>
                <TH>{t("onTime")}</TH>
              </TR>
            </THead>
            <TBody>
              {list.map((row) => (
                <TR key={`${str(row.department)}-${str(row.owner_role)}`}>
                  <TD className="font-medium">{str(row.department)}</TD>
                  <TD>{roles.has(str(row.owner_role)) ? roles(str(row.owner_role)) : str(row.owner_role)}</TD>
                  <TD className="tabular">{n(row.total)}</TD>
                  <TD className="tabular">{n(row.done)}</TD>
                  <TD className="tabular">{n(row.overdue)}</TD>
                  <TD className="tabular">{pct(row.on_time_ratio)}</TD>
                </TR>
              ))}
            </TBody>
          </Table>
        )}
      </Section>
    </div>
  );
}

function Probation({ data }: { data: Data }) {
  const t = useTranslations("reports");
  const { pct } = useFormat();
  const upcoming = rows(data.upcoming);
  return (
    <div className="grid gap-6">
      <div className="grid gap-4 sm:grid-cols-3">
        <Stat label={t("decidedOnTime")} value={pct(data.decided_on_time_ratio)} />
      </div>
      <div className="grid gap-6 lg:grid-cols-[2fr_1fr]">
        <Section title={t("upcoming")}>
          {upcoming.length === 0 ? (
            <Empty />
          ) : (
            <Table>
              <THead>
                <TR>
                  <TH>{t("person")}</TH>
                  <TH>{t("due")}</TH>
                  <TH>{t("state")}</TH>
                </TR>
              </THead>
              <TBody>
                {upcoming.map((row) => (
                  <TR key={str(row.review_id)}>
                    <TD>
                      <Link
                        href={`/probation/${str(row.review_id)}`}
                        className="font-medium text-accent hover:underline"
                      >
                        {str(row.name_fa)}
                      </Link>
                    </TD>
                    <TD>
                      <Day value={str(row.due_date)} />
                    </TD>
                    <TD>
                      <StatusBadge kind="probation" value={str(row.status)} />
                    </TD>
                  </TR>
                ))}
              </TBody>
            </Table>
          )}
        </Section>
        <Breakdown title={t("decisions")} value={data.decided} kind="decision" />
      </div>
    </div>
  );
}

function Contracts({ data }: { data: Data }) {
  const t = useTranslations("reports");
  const { n } = useFormat();
  return (
    <div className="grid gap-6">
      <div className="grid gap-4 sm:grid-cols-3">
        <Stat label={t("medianHours")} value={n(data.median_hours_to_sign)} goodWhen="down" />
        <Stat label={t("declined")} value={n(data.declined)} goodWhen="down" />
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <Breakdown title={t("byStatus")} value={data.by_status} kind="contract" />
        <Breakdown title={t("methods")} value={data.methods} kind="method" />
      </div>
    </div>
  );
}

function Documents({ data }: { data: Data }) {
  const t = useTranslations("reports");
  const { n, pct } = useFormat();
  return (
    <div className="grid gap-6">
      <div className="grid gap-4 sm:grid-cols-3">
        <Stat label={t("completeness")} value={pct(data.completeness)} />
        <Stat label={t("mismatch")} value={n(data.with_mismatch)} goodWhen="down" />
        <Stat label={t("corrections")} value={n(data.correction_requests)} goodWhen="down" />
      </div>
      <Breakdown title={t("byStatus")} value={data.by_status} kind="document" />
    </div>
  );
}

function Checkins({ data }: { data: Data }) {
  const t = useTranslations("reports");
  const milestones = useTranslations("status.milestone");
  const { n, pct, digits } = useFormat();
  const all = record(data.milestones);
  const min = num(data.min_group) ?? 5;
  const keys = Object.keys(all);
  if (keys.length === 0) return <Empty />;
  return (
    <div className="grid gap-6 lg:grid-cols-3">
      {keys.map((key) => {
        const milestone = record(all[key]);
        const aggregate = record(milestone.aggregate);
        const means = counts(aggregate.means);
        return (
          <Section key={key} title={milestones.has(key) ? milestones(key) : key}>
            <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-sm">
              <dt className="text-muted">{t("sent")}</dt>
              <dd className="tabular font-medium">{n(milestone.sent)}</dd>
              <dt className="text-muted">{t("responseRate")}</dt>
              <dd className="tabular font-medium">{pct(milestone.response_rate)}</dd>
              <dt className="text-muted">{t("respondents")}</dt>
              <dd className="tabular font-medium">{n(aggregate.respondents ?? 0)}</dd>
            </dl>
            {aggregate.hidden === true || means.length === 0 ? (
              <p className="mt-4 text-xs text-muted">{t("hidden", { min: digits(min) })}</p>
            ) : (
              <BarList
                className="mt-4"
                caption={t("means")}
                max={5}
                data={means.map(([question, mean]) => ({ label: question, value: mean, display: n(mean) }))}
              />
            )}
          </Section>
        );
      })}
    </div>
  );
}

const VIEWS: Record<ReportName, (props: { data: Data }) => ReactNode> = {
  overview: Overview,
  readiness: Readiness,
  tasks: Tasks,
  probation: Probation,
  contracts: Contracts,
  documents: Documents,
  "check-ins": Checkins,
};

/** One report, drawn from the API's JSON: tiles for the headline numbers, bars and tables. */
export function ReportView({ name, data }: { name: ReportName; data: Data }) {
  const View = VIEWS[name];
  return <View data={data} />;
}
