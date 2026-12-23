import { Badge, type BadgeTone } from "@resana/ui/badge";
import { useTranslations } from "next-intl";
import type { ReactNode } from "react";
import { type Clause, type ClauseChange, type ClauseStatus, countChanges, type DiffOp } from "@/lib/diff";

const TONE: Record<ClauseStatus, BadgeTone> = {
  changed: "warning",
  added: "success",
  removed: "danger",
  unchanged: "neutral",
};

// Each changed run is isolated so adjacent Latin placeholders ({{start_date}}) keep the order of
// the Persian sentence; colour is never the only cue (underline, strike-through, hidden labels).
const INSERT = "rounded-sm bg-success-soft px-0.5 text-success-fg underline decoration-2 underline-offset-4";
const DELETE = "rounded-sm bg-danger-soft px-0.5 text-danger-fg line-through decoration-2";
const ISOLATE = "[unicode-bidi:isolate]";

function Inserted({ label, children }: { label: string; children: ReactNode }) {
  return (
    <ins className={`${INSERT} ${ISOLATE}`}>
      <span className="sr-only">{label} </span>
      {children}
    </ins>
  );
}

function Deleted({ label, children }: { label: string; children: ReactNode }) {
  return (
    <del className={`${DELETE} ${ISOLATE}`}>
      <span className="sr-only">{label} </span>
      {children}
    </del>
  );
}

function Ops({ ops, labels }: { ops: readonly DiffOp[]; labels: { insert: string; delete: string } }) {
  return ops.map((op, index) =>
    op.op === "equal" ? (
      <span key={index}>{op.text}</span>
    ) : op.op === "insert" ? (
      <Inserted key={index} label={labels.insert}>
        {op.text}
      </Inserted>
    ) : (
      <Deleted key={index} label={labels.delete}>
        {op.text}
      </Deleted>
    ),
  );
}

export interface VersionDiffProps {
  changes: readonly ClauseChange[];
  /** Full clauses of the older and newer version (added and removed clauses show their text). */
  before: readonly Clause[];
  after: readonly Clause[];
  /** The template's language: a Persian contract reads right to left even on the English panel. */
  language: string;
  variables?: Record<string, string[]>;
  rules?: Record<string, string[]>;
}

/** Clause-by-clause differences between two versions of a contract template, words marked. */
export function VersionDiff({ changes, before, after, language, variables = {}, rules = {} }: VersionDiffProps) {
  const t = useTranslations("templates.diff");
  const counts = countChanges(changes);
  const labels = { insert: t("srInsert"), delete: t("srDelete") };
  const dir = language === "fa" ? "rtl" : "ltr";
  const shown = changes.filter((change) => change.status !== "unchanged");
  const unchanged = changes.filter((change) => change.status === "unchanged");
  const extras = [
    ...(variables.added ?? []).map((name) => t("variableAdded", { name })),
    ...(variables.removed ?? []).map((name) => t("variableRemoved", { name })),
    ...(rules.added ?? []).map((name) => t("ruleAdded", { name })),
    ...(rules.removed ?? []).map((name) => t("ruleRemoved", { name })),
    ...(rules.changed ?? []).map((name) => t("ruleChanged", { name })),
  ];
  return (
    <div className="grid gap-5">
      <ul className="flex flex-wrap gap-2" aria-label={t("summary")}>
        {(["changed", "added", "removed", "unchanged"] as const).map((status) => (
          <li key={status}>
            <Badge tone={TONE[status]} dot>
              {t(`count.${status}`, { count: counts[status] })}
            </Badge>
          </li>
        ))}
      </ul>
      <p className="flex flex-wrap items-center gap-3 text-xs text-muted">
        {t("legend")}
        <ins className={INSERT}>{t("legendInsert")}</ins>
        <del className={DELETE}>{t("legendDelete")}</del>
      </p>
      {shown.length === 0 ? (
        <p className="text-sm text-muted">{t("same")}</p>
      ) : (
        <ol className="grid gap-3">
          {shown.map((change) => {
            const clause =
              change.status === "removed"
                ? before.find((c) => c.id === change.id)
                : after.find((c) => c.id === change.id);
            const whole = clause ? `${clause.title}\n${clause.body}` : change.title;
            return (
              <li key={change.id} className="rounded-control border border-line p-4">
                <p className="mb-2 flex flex-wrap items-center gap-2 text-xs">
                  <Badge tone={TONE[change.status]} dot>
                    {t(`status.${change.status}`)}
                  </Badge>
                  <code className="num-latin text-muted" dir="ltr">
                    {change.id}
                  </code>
                </p>
                <div dir={dir} lang={language} className="whitespace-pre-line text-sm leading-8 first-line:font-bold">
                  {change.status === "changed" ? (
                    <Ops ops={change.ops} labels={labels} />
                  ) : change.status === "added" ? (
                    <Inserted label={labels.insert}>{whole}</Inserted>
                  ) : (
                    <Deleted label={labels.delete}>{whole}</Deleted>
                  )}
                </div>
              </li>
            );
          })}
        </ol>
      )}
      {extras.length ? (
        <ul className="grid list-inside list-disc gap-1 text-sm">
          {extras.map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>
      ) : null}
      {unchanged.length ? (
        <details className="text-sm">
          <summary className="cursor-pointer text-muted">{t("unchangedList", { count: unchanged.length })}</summary>
          <ul dir={dir} lang={language} className="mt-2 grid list-inside list-disc gap-1">
            {unchanged.map((change) => (
              <li key={change.id}>{change.title || change.id}</li>
            ))}
          </ul>
        </details>
      ) : null}
    </div>
  );
}
