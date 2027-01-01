import { toLatinDigits } from "@resana/ui/format";
import type { Problem } from "./api/problem";
import { wageRials } from "./toman";

/**
 * Reading the panel's forms the way people type them in Iran (Persian digits, separators, spaces)
 * into what the API takes, and the API's problems back into field errors. Pure: the server actions
 * in actions.ts send what these build.
 */

/** A text field, trimmed ("" when missing). */
export function text(form: FormData, name: string): string {
  const value = form.get(name);
  return typeof value === "string" ? value.trim() : "";
}

/** A text field, trimmed; empty → null (the API's "not given"). */
export function optional(form: FormData, name: string): string | null {
  return text(form, name) || null;
}

/** A value from a closed list, or the fallback (forms post strings; the API takes literals). */
export function oneOf<T extends string>(value: string, allowed: readonly T[], fallback: T): T {
  return (allowed as readonly string[]).includes(value) ? (value as T) : fallback;
}

/** The non-empty values of a repeated field (checkboxes, a multi-select). */
export function list(form: FormData, name: string): string[] {
  return form.getAll(name).filter((value): value is string => typeof value === "string" && value !== "");
}

/**
 * The Idempotency-Key of a request: the one the form was rendered with, so a retried submit is the
 * same request; a fresh one for a button that has no form.
 */
export function idempotencyKey(form?: FormData): { "Idempotency-Key": string } {
  const sent = form?.get("idempotency_key");
  return { "Idempotency-Key": typeof sent === "string" && sent ? sent : crypto.randomUUID() };
}

/** Missing amounts default to zero. A malformed amount must never become a different wage. */
export function rials(form: FormData, name: string): number | null {
  const value = text(form, name);
  return value ? wageRials(value) : 0;
}

/** A positive whole number, or null (Persian digits accepted). */
export function positive(form: FormData, name: string): number | null {
  const digits = toLatinDigits(text(form, name));
  const value = Number(digits);
  return /^\d+$/.test(digits) && Number.isSafeInteger(value) && value > 0 ? value : null;
}

export function insuranceDay(form: FormData): number | null | undefined {
  const field = "insurance_task_due_day";
  if (!form.has(field)) return undefined;
  if (!text(form, field)) return null;
  const day = positive(form, field);
  return day !== null && day <= 31 ? day : undefined;
}

/** The bulk send's channels: SMS and e-mail unless the form narrowed them. */
export function channels(form: FormData): ("sms" | "email")[] {
  const chosen = form.getAll("channels").filter((c): c is "sms" | "email" => c === "sms" || c === "email");
  return chosen.length ? chosen : ["sms", "email"];
}

export interface Workplace {
  id: string;
  name: string;
  address: string | null;
}

/** Workplaces sent back as they were: PUT replaces the whole section, so omitting them deletes them. */
export function workplaces(form: FormData): Workplace[] {
  try {
    const parsed: unknown = JSON.parse(text(form, "workplaces") || "[]");
    if (!Array.isArray(parsed)) return [];
    return parsed.flatMap((w: { id?: unknown; name?: unknown; address?: unknown }) =>
      typeof w?.id === "string" && typeof w.name === "string"
        ? [{ id: w.id, name: w.name, address: typeof w.address === "string" ? w.address : null }]
        : [],
    );
  } catch {
    return [];
  }
}

/** The id of a handbook article made from its title: lower-case Latin words joined with hyphens
 * (at most 50 characters), or a fresh `article-…` id when the title has none (Persian titles). */
export function articleSlug(title: string, now: number = Date.now()): string {
  const slug = title
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 50)
    .replace(/-+$/g, "");
  return slug || `article-${now.toString(36)}`;
}

/** Field → message from an RFC 9457 problem: its validation errors, and the field it names. */
export function fieldErrors(problem: Problem): Record<string, string> | undefined {
  const fields: Record<string, string> = {};
  const issues = Array.isArray(problem.errors) ? (problem.errors as { loc?: unknown[]; msg?: string }[]) : [];
  for (const issue of issues) {
    const name = [...(issue.loc ?? [])].reverse().find((part) => typeof part === "string" && part !== "body");
    if (typeof name === "string") fields[name] = issue.msg ?? problem.title;
  }
  if (typeof problem.field === "string") fields[problem.field] = problem.title;
  return Object.keys(fields).length ? fields : undefined;
}
