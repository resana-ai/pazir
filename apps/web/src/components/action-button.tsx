"use client";

import { Button } from "@resana/ui/button";
import { ConfirmDialog } from "@resana/ui/dialog";
import { Field } from "@resana/ui/field";
import { Textarea } from "@resana/ui/input";
import { NativeSelect } from "@resana/ui/select";
import { toast } from "@resana/ui/toast";
import { useTranslations } from "next-intl";
import { type ComponentProps, type ReactNode, useState, useTransition } from "react";
import type { ActionResult } from "@/lib/action-result";

type Variant = ComponentProps<typeof Button>["variant"];

function report(result: ActionResult, success: string, fallback: string) {
  if (result.ok) toast({ title: success, tone: "success" });
  else toast({ title: result.message ?? fallback, tone: "danger" });
}

/**
 * A button that runs one server action and says how it went; the action revalidates the page, so
 * it shows the new state without a refresh from here.
 */
export function ActionButton({
  action,
  label,
  success,
  icon,
  variant = "outline",
  size = "sm",
  openUrl = false,
}: {
  action: () => Promise<ActionResult>;
  label: ReactNode;
  success: string;
  icon?: ReactNode;
  variant?: Variant;
  size?: ComponentProps<typeof Button>["size"];
  /** Open `data.url` of the result in a new tab (short-lived document links). */
  openUrl?: boolean;
}) {
  const common = useTranslations("common");
  const [pending, start] = useTransition();
  return (
    <Button
      type="button"
      variant={variant}
      size={size}
      loading={pending}
      onClick={() =>
        start(async () => {
          const result = await action();
          report(result, success, common("unknownError"));
          if (result.ok && openUrl && typeof result.data?.url === "string") {
            window.open(result.data.url, "_blank", "noopener,noreferrer");
          }
        })
      }
    >
      {icon}
      {label}
    </Button>
  );
}

/**
 * An action that reaches other people (invitations, a bulk send): an explicit confirmation first,
 * then a message worded from the result (`success` may count what worked).
 */
export function ConfirmButton({
  action,
  label,
  title,
  description,
  success,
  icon,
  variant = "outline",
}: {
  action: () => Promise<ActionResult>;
  label: ReactNode;
  title: ReactNode;
  description?: ReactNode;
  success: string | ((result: ActionResult) => string);
  icon?: ReactNode;
  variant?: Variant;
}) {
  const common = useTranslations("common");
  const [open, setOpen] = useState(false);
  const [pending, start] = useTransition();
  return (
    <ConfirmDialog
      open={open}
      onOpenChange={setOpen}
      trigger={
        <Button type="button" variant={variant} size="sm">
          {icon}
          {label}
        </Button>
      }
      title={title}
      description={description}
      confirmLabel={common("confirm")}
      cancelLabel={common("cancel")}
      loading={pending}
      onConfirm={() =>
        start(async () => {
          const result = await action();
          report(result, typeof success === "function" ? success(result) : success, common("unknownError"));
          if (result.ok) setOpen(false);
        })
      }
    />
  );
}

/**
 * A consequential action that needs a reason first (withdraw, waive, ask for a fix): a confirm
 * dialog with a required text, or a choice of reasons when `choices` is given.
 */
export function ReasonButton({
  action,
  label,
  title,
  description,
  success,
  choices,
  reasonLabel,
  tone = "primary",
  variant = "outline",
  minLength = 5,
}: {
  action: (reason: string) => Promise<ActionResult>;
  label: ReactNode;
  title: ReactNode;
  description?: ReactNode;
  success: string;
  choices?: { value: string; label: string }[];
  reasonLabel?: string;
  tone?: "primary" | "danger";
  variant?: Variant;
  minLength?: number;
}) {
  const common = useTranslations("common");
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState(choices?.[0]?.value ?? "");
  const [pending, start] = useTransition();
  const valid = choices ? Boolean(reason) : reason.trim().length >= minLength;
  return (
    <ConfirmDialog
      open={open}
      onOpenChange={setOpen}
      trigger={
        <Button type="button" variant={variant} size="sm">
          {label}
        </Button>
      }
      title={title}
      description={description}
      confirmLabel={common("confirm")}
      cancelLabel={common("cancel")}
      tone={tone}
      loading={pending}
      confirmDisabled={!valid}
      onConfirm={() =>
        start(async () => {
          const result = await action(reason.trim());
          report(result, success, common("unknownError"));
          if (result.ok) setOpen(false);
        })
      }
    >
      {choices ? (
        <Field label={reasonLabel ?? common("reason")}>
          <NativeSelect value={reason} onChange={(event) => setReason(event.target.value)}>
            {choices.map((choice) => (
              <option key={choice.value} value={choice.value}>
                {choice.label}
              </option>
            ))}
          </NativeSelect>
        </Field>
      ) : (
        <Field label={reasonLabel ?? common("reason")} hint={common("reasonHint")} required>
          <Textarea rows={3} value={reason} onChange={(event) => setReason(event.target.value)} />
        </Field>
      )}
    </ConfirmDialog>
  );
}
