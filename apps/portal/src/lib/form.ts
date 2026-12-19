import type { Problem } from "./api/problem";
import { TYPES } from "./chunks";

/**
 * Reading the portal's forms into what the API takes, and the API's problems back into field
 * errors. Pure: the server actions in actions.ts send what these build.
 */

/** A text field, trimmed; empty or missing → null (the API's "not given"). */
export function text(form: FormData, name: string): string | null {
  const value = form.get(name);
  return typeof value === "string" && value.trim() ? value.trim() : null;
}

/**
 * The Idempotency-Key of a request: the one the form was rendered with, so a retried submit is the
 * same request; a fresh one for a button that has no form.
 */
export function idempotencyKey(form?: FormData): { "Idempotency-Key": string } {
  const sent = form?.get("idempotency_key");
  return { "Idempotency-Key": typeof sent === "string" && sent ? sent : crypto.randomUUID() };
}

/** The emergency contact, only when both the name and the phone were given. */
export function emergencyContact(form: FormData): { name: string; phone: string } | null {
  const name = text(form, "emergency_name");
  const phone = text(form, "emergency_phone");
  return name && phone ? { name, phone } : null;
}

/** A file's type as the API takes it: one of the accepted types (the phone checked it already). */
export function uploadType(contentType: string): (typeof TYPES)[number] {
  return TYPES.find((type) => type === contentType) ?? "application/pdf";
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
