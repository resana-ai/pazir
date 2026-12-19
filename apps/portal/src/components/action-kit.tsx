"use client";

import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { toast } from "@resana/ui/toast";
import { useTranslations } from "next-intl";
import { type ComponentProps, type ReactNode, useActionState, useEffect, useRef, useTransition } from "react";
import { useRouter } from "@/i18n/navigation";
import type { ActionResult } from "@/lib/action-result";

type Variant = ComponentProps<typeof Button>["variant"];

/** One server action behind a button; on success it says so and goes where the step continues. */
export function ActionButton({
  action,
  label,
  success,
  then,
  variant = "primary",
  block = false,
  icon,
}: {
  action: () => Promise<ActionResult>;
  label: ReactNode;
  success: string;
  /** Where to go next (a portal path); stays when omitted (the action refreshed the page's data). */
  then?: string;
  variant?: Variant;
  block?: boolean;
  icon?: ReactNode;
}) {
  const common = useTranslations("common");
  const router = useRouter();
  const [pending, start] = useTransition();
  return (
    <Button
      type="button"
      variant={variant}
      block={block}
      loading={pending}
      onClick={() =>
        start(async () => {
          const result = await action();
          if (!result.ok) {
            toast({ title: result.message ?? common("unknownError"), tone: "danger" });
            return;
          }
          toast({ title: success, tone: "success" });
          if (typeof result.data?.url === "string") window.open(result.data.url, "_blank", "noopener,noreferrer");
          if (then) router.push(then);
        })
      }
    >
      {icon}
      {label}
    </Button>
  );
}

export type FormAction = (state: ActionResult, form: FormData) => Promise<ActionResult>;

/** A form bound to a server action with one Idempotency-Key per attempt. */
export function useActionForm(action: FormAction, success: string, onSuccess?: (result: ActionResult) => void) {
  const [state, dispatch, pending] = useActionState(action, { ok: false } as ActionResult);
  const key = useRef<string | null>(null);
  const done = useRef(onSuccess);
  useEffect(() => {
    done.current = onSuccess;
  });
  useEffect(() => {
    if (state.ok) {
      key.current = null;
      toast({ title: success, tone: "success" });
      done.current?.(state);
    }
  }, [state, success]);
  const submit = (form: FormData) => {
    key.current ??= crypto.randomUUID();
    form.set("idempotency_key", key.current);
    dispatch(form);
  };
  return { state, submit, pending, error: (name: string) => state.fields?.[name] };
}

export function FormError({ state }: { state: ActionResult }) {
  const common = useTranslations("common");
  if (state.ok || !state.message) return null;
  return (
    <Alert tone="danger" title={common("error")} role="alert">
      {state.message}
    </Alert>
  );
}
