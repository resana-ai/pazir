import { isProblem } from "./api/problem";
import { fieldErrors } from "./form";

/** What a server action returns to the form or button that called it (safe to import anywhere). */
export interface ActionResult {
  ok: boolean;
  /** Localised problem title from the API (Accept-Language). */
  message?: string;
  code?: string;
  /** Field → message, from validation problems or a problem's `field`. */
  fields?: Record<string, string>;
  /** Small values the caller needs next (an id, a challenge, a link). */
  data?: Record<string, unknown>;
}

/** An API call's outcome as the API client gives it. */
export interface Answer {
  data?: unknown;
  error?: unknown;
  response: Response;
}

/** The API's answer as a result: the body's small values, or its problem as a message and fields. */
export function resultOf({ data, error, response }: Answer): ActionResult {
  if (response.ok) {
    const body = data && typeof data === "object" ? (data as Record<string, unknown>) : undefined;
    return { ok: true, data: body };
  }
  if (isProblem(error)) return { ok: false, message: error.title, code: error.code, fields: fieldErrors(error) };
  return { ok: false, message: response.statusText || String(response.status), code: "unexpected" };
}
