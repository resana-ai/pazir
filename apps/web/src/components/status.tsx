import { Badge, type BadgeTone } from "@resana/ui/badge";
import { useTranslations } from "next-intl";

/** The lifecycles shown as badges; labels live in messages under `status.<kind>`. */
export type StatusKind =
  | "newHire"
  | "readiness"
  | "contract"
  | "offer"
  | "document"
  | "task"
  | "equipment"
  | "checkin"
  | "probation"
  | "version";

const TONES: Record<StatusKind, Record<string, BadgeTone>> = {
  newHire: {
    draft: "neutral",
    invited: "info",
    offer_accepted: "info",
    contract_signed: "product",
    preboarding: "product",
    onboarding: "success",
    probation: "warning",
    confirmed: "success",
    not_confirmed: "danger",
    left: "neutral",
    withdrawn: "neutral",
  },
  readiness: { ready: "success", at_risk: "warning", blocked: "danger" },
  contract: {
    draft: "neutral",
    approved: "info",
    sent: "warning",
    employee_signed: "product",
    completed: "success",
    declined: "danger",
    voided: "neutral",
    superseded: "neutral",
  },
  offer: {
    draft: "neutral",
    sent: "warning",
    accepted: "success",
    declined: "danger",
    expired: "neutral",
    withdrawn: "neutral",
  },
  document: {
    requested: "neutral",
    uploaded: "info",
    accepted: "success",
    rejected: "danger",
    waived: "outline",
    purged: "neutral",
  },
  task: { pending: "warning", done: "success", skipped: "neutral", cancelled: "neutral" },
  equipment: { planned: "neutral", ready: "info", handed_over: "success" },
  checkin: { open: "warning", answered: "success", closed: "neutral" },
  probation: {
    scheduled: "neutral",
    open: "warning",
    awaiting_decision: "info",
    decided: "success",
    cancelled: "neutral",
  },
  version: { draft: "neutral", in_review: "warning", approved: "success", retired: "neutral" },
};

export function toneOf(kind: StatusKind, value: string): BadgeTone {
  return TONES[kind][value] ?? "neutral";
}

export function StatusBadge({ kind, value }: { kind: StatusKind; value: string }) {
  const t = useTranslations(`status.${kind}`);
  return (
    <Badge tone={toneOf(kind, value)} dot>
      {t.has(value) ? t(value) : value}
    </Badge>
  );
}

/** A stock version can be available before anyone has reviewed its wording. */
export function TemplateStatus({ base, value }: { base: boolean; value: string }) {
  const t = useTranslations("status.version");
  if (base && value === "approved") {
    return (
      <Badge tone="warning" dot>
        {t("reviewNeeded")}
      </Badge>
    );
  }
  return <StatusBadge kind="version" value={value} />;
}
