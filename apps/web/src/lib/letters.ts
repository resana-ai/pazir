/**
 * Letter templates (`/v1/letter-templates`): Resana's base letters and the
 * organisation's own wording of them, which requires approval by a legal reviewer.
 */
export const LETTER_KINDS = [
  "welcome",
  "probation_confirmed",
  "probation_not_confirmed",
  "probation_extended",
  "equipment_receipt",
] as const;

export type LetterKind = (typeof LETTER_KINDS)[number];

export interface LetterTemplate {
  id: string;
  kind: string;
  number: number;
  title: string;
  body: string;
  status: string;
  base: boolean;
  version: number;
  legal_review?: Record<string, unknown> | null;
}

/** Values the API fills in when a letter is issued (`services/letters.py`). */
export const PLACEHOLDERS: Record<LetterKind, readonly string[]> = {
  welcome: ["employee_name", "employer_legal_name", "start_date", "buddy_name"],
  probation_confirmed: ["employee_name", "employer_legal_name", "position_title", "date"],
  probation_not_confirmed: ["employee_name", "employer_legal_name", "position_title", "date"],
  probation_extended: ["employee_name", "employer_legal_name", "position_title", "extend_until"],
  equipment_receipt: ["employee_name", "date", "items"],
};

/** The letters of one kind: the organisation's versions (newest first), then Resana's base. */
export function lettersOfKind(all: readonly LetterTemplate[], kind: string) {
  const own = all.filter((l) => l.kind === kind && !l.base).sort((a, b) => b.number - a.number);
  const base = all.find((l) => l.kind === kind && l.base) ?? null;
  return {
    own,
    base,
    /** What an issued letter uses: the organisation's approved version, else the base. */
    inUse: own.find((l) => l.status === "approved") ?? base,
    /** A version still being written or reviewed (one at a time keeps review simple). */
    open: own.find((l) => l.status === "draft" || l.status === "in_review") ?? null,
  };
}

/** Text and `{{placeholder}}` parts of a letter body, for showing placeholders apart. */
export function bodyParts(body: string): { text: string; placeholder: boolean }[] {
  return body
    .split(/(\{\{\s*[a-z_]+\s*\}\})/)
    .filter(Boolean)
    .map((part) => ({ text: part, placeholder: /^\{\{\s*[a-z_]+\s*\}\}$/.test(part) }));
}
