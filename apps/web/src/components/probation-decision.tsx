"use client";

import { Button } from "@resana/ui/button";
import { ConfirmDialog } from "@resana/ui/dialog";
import { Field } from "@resana/ui/field";
import { formatDate } from "@resana/ui/format";
import { NativeSelect } from "@resana/ui/select";
import { toast } from "@resana/ui/toast";
import { useLocale, useTranslations } from "next-intl";
import { useState, useTransition } from "react";
import { decideProbation } from "@/lib/actions";
import { addDays } from "@/lib/calendar";

type Props = {
  reviewId: string;
  due: string;
  maxDays: number;
  proposed: string | null;
};

export function ProbationDecision({ reviewId, due, maxDays, proposed }: Props) {
  const t = useTranslations("probation");
  const decisions = useTranslations("status.decision");
  const common = useTranslations("common");
  const locale = useLocale() as "fa" | "en";
  const [open, setOpen] = useState(false);
  const [pending, start] = useTransition();
  const [decision, setDecision] = useState("confirm");
  const [until, setUntil] = useState("");
  const dates = Array.from({ length: maxDays }, (_, index) => addDays(due, index + 1));
  const end = proposed ?? until;
  const valid = decision !== "extend" || dates.includes(end);

  function submit() {
    if (!valid || pending) return;
    start(async () => {
      const result = await decideProbation(reviewId, decision, "", decision === "extend" ? end : null);
      if (result.ok) {
        toast({ title: t("decided"), tone: "success" });
        setOpen(false);
      } else {
        toast({ title: result.message ?? common("unknownError"), tone: "danger" });
      }
    });
  }

  return (
    <ConfirmDialog
      open={open}
      onOpenChange={setOpen}
      trigger={
        <Button type="button" variant="product" size="sm">
          {t("decide")}
        </Button>
      }
      title={t("decide")}
      description={t("reviewDecision")}
      confirmLabel={common("confirm")}
      cancelLabel={common("cancel")}
      loading={pending}
      confirmDisabled={!valid}
      onConfirm={submit}
    >
      <Field label={t("decision")}>
        <NativeSelect value={decision} disabled={pending} onChange={(event) => setDecision(event.target.value)}>
          <option value="confirm">{decisions("confirm")}</option>
          <option value="not_confirm">{decisions("not_confirm")}</option>
          {maxDays > 0 ? <option value="extend">{decisions("extend")}</option> : null}
        </NativeSelect>
      </Field>
      {decision === "extend" ? (
        <Field label={t("extendUntil")} required className="mt-4">
          <NativeSelect
            value={end}
            disabled={pending || proposed !== null}
            onChange={(event) => setUntil(event.target.value)}
          >
            <option value="">{t("chooseDate")}</option>
            {dates.map((iso) => (
              <option key={iso} value={iso}>
                {formatDate(iso, locale, "long")}
              </option>
            ))}
          </NativeSelect>
        </Field>
      ) : null}
    </ConfirmDialog>
  );
}
