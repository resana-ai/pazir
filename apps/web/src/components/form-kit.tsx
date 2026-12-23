"use client";

import { Alert } from "@resana/ui/alert";
import { toast } from "@resana/ui/toast";
import { useTranslations } from "next-intl";
import { useActionState, useEffect, useRef } from "react";
import type { ActionResult } from "@/lib/action-result";

/** A server action a form posts to (the page binds the ids it needs). */
export type FormAction = (state: ActionResult, form: FormData) => Promise<ActionResult>;

/**
 * A form bound to a server action: one Idempotency-Key per attempt (a double click or a retry
 * after a timeout is answered once by the API), a toast when it works and field errors when not.
 */
export function useActionForm(action: FormAction, success: string, onSuccess?: (result: ActionResult) => void) {
  const latest = useRef({ action, success, onSuccess });
  useEffect(() => {
    latest.current = { action, success, onSuccess };
  });
  const [state, dispatch, pending] = useActionState(async (previous: ActionResult, form: FormData) => {
    const result = await latest.current.action(previous, form);
    // announced as soon as it worked: the refreshed page may no longer hold this form (a dialog
    // whose button goes away once its draft exists), and then no effect of it would run
    if (result.ok) toast({ title: latest.current.success, tone: "success" });
    return result;
  }, {} as ActionResult);
  const key = useRef<string | null>(null);
  useEffect(() => {
    if (state.ok) {
      key.current = null; // the next submission is a new request
      latest.current.onSuccess?.(state);
    }
  }, [state]);
  const submit = (form: FormData) => {
    key.current ??= crypto.randomUUID();
    form.set("idempotency_key", key.current);
    dispatch(form);
  };
  const error = (name: string) => state.fields?.[name];
  return { state, submit, pending, error };
}

/** The problem the API returned, worded by the API in the reader's language. */
export function FormError({ state }: { state: ActionResult }) {
  const common = useTranslations("common");
  if (state.ok || (!state.message && !state.code)) return null;
  if (state.code === "receipt_redacted") {
    return (
      <Alert tone="info" title={common("alreadyRecorded")} role="alert">
        {state.message}
        <button type="button" className="block min-h-11 underline" onClick={() => window.location.reload()}>
          {common("refreshPage")}
        </button>
      </Alert>
    );
  }
  return (
    <Alert tone="danger" title={common("error")} role="alert">
      {state.message ?? common("unknownError")}
    </Alert>
  );
}
