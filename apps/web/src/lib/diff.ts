/**
 * Contract template versions and their clause-by-clause diff
 * (`GET /v1/template-versions/{id}/diff?against=…`). The API types clauses and diff entries as
 * free-form objects; these helpers narrow them once so the page never trusts a shape blindly.
 */
export type ClauseStatus = "added" | "removed" | "changed" | "unchanged";

export interface DiffOp {
  op: "equal" | "insert" | "delete";
  text: string;
}

export interface ClauseChange {
  id: string;
  status: ClauseStatus;
  title: string;
  ops: DiffOp[];
}

export interface Clause {
  id: string;
  title: string;
  body: string;
  locked: boolean;
}

const STATUSES: readonly ClauseStatus[] = ["added", "removed", "changed", "unchanged"];
const OPS: readonly DiffOp["op"][] = ["equal", "insert", "delete"];

const text = (value: unknown): string => (typeof value === "string" ? value : "");

/** Clauses of a version (older versions used `title_fa`/`body_fa`). */
export function clausesOf(raw: readonly Record<string, unknown>[]): Clause[] {
  return raw.map((clause, index) => ({
    id: text(clause.id) || String(index + 1),
    title: text(clause.title) || text(clause.title_fa),
    body: text(clause.body) || text(clause.body_fa) || text(clause.text_fa),
    locked: clause.locked === true,
  }));
}

/** The diff's entries, in the order of the newer version (removed clauses last). */
export function changesOf(raw: readonly Record<string, unknown>[]): ClauseChange[] {
  return raw.flatMap((entry) => {
    const status = STATUSES.find((s) => s === entry.status);
    const id = text(entry.clause_id);
    if (!status || !id) return [];
    const ops = Array.isArray(entry.ops)
      ? (entry.ops as Record<string, unknown>[]).flatMap((op) => {
          const kind = OPS.find((o) => o === op.op);
          return kind ? [{ op: kind, text: text(op.text) }] : [];
        })
      : [];
    return [{ id, status, title: text(entry.title), ops }];
  });
}

export function countChanges(changes: readonly ClauseChange[]): Record<ClauseStatus, number> {
  const counts: Record<ClauseStatus, number> = { added: 0, removed: 0, changed: 0, unchanged: 0 };
  for (const change of changes) counts[change.status] += 1;
  return counts;
}

/** Words added and removed in one changed clause (whitespace does not count). */
export function wordCounts(ops: readonly DiffOp[]): { inserted: number; deleted: number } {
  const words = (value: string) => value.split(/\s+/).filter(Boolean).length;
  return {
    inserted: ops.filter((o) => o.op === "insert").reduce((sum, o) => sum + words(o.text), 0),
    deleted: ops.filter((o) => o.op === "delete").reduce((sum, o) => sum + words(o.text), 0),
  };
}

export interface VersionOption {
  id: string;
  number: number;
  title: string;
  status: string;
  base?: boolean;
}

/**
 * The pair to compare: `to` defaults to the version on the page and `from` to the one before it
 * (or the base version it was copied from); a pair of the same version is no comparison.
 */
export function comparePair(
  options: readonly VersionOption[],
  current: string,
  query: { from?: string; to?: string },
): { from: string | null; to: string } {
  const known = (id?: string) => (id && options.some((o) => o.id === id) ? id : undefined);
  const to = known(query.to) ?? current;
  const own = options.filter((o) => !o.base).sort((a, b) => b.number - a.number);
  const target = options.find((o) => o.id === to);
  const previous = own.find((o) => !target?.base && o.number < (target?.number ?? 0))?.id;
  const base = options.find((o) => o.base)?.id;
  const from = known(query.from) ?? previous ?? (to === base ? undefined : base);
  return { from: from && from !== to ? from : null, to };
}
