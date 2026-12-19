"use client";

import { Button } from "@resana/ui/button";
import { Checkbox } from "@resana/ui/checkbox";
import { Field } from "@resana/ui/field";
import { Label, Textarea } from "@resana/ui/input";
import { RadioGroup } from "@resana/ui/radio-group";
import { toast } from "@resana/ui/toast";
import { useLocale, useTranslations } from "next-intl";
import { useState, useTransition } from "react";
import { useRouter } from "@/i18n/navigation";
import type { ActionResult } from "@/lib/action-result";

export interface Question {
  id: string;
  type: "scale" | "choice" | "text";
  text_fa: string;
  text_en?: string;
  required?: boolean;
  options?: string[];
}

/** A check-in in under two minutes: scales, a choice or two and an optional free text. */
export function CheckinForm({
  questions,
  answer,
}: {
  questions: Question[];
  /** Sends the answers (the page binds the check-in); `share` lets the manager read them. */
  answer: (answers: Record<string, unknown>, share: boolean) => Promise<ActionResult>;
}) {
  const t = useTranslations("checkins");
  const common = useTranslations("common");
  const locale = useLocale();
  const router = useRouter();
  const [answers, setAnswers] = useState<Record<string, string | number>>({});
  const [share, setShare] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [pending, start] = useTransition();
  const missing = questions.some((q) => q.required && (answers[q.id] === undefined || answers[q.id] === ""));
  const set = (key: string, value: string | number) => setAnswers((current) => ({ ...current, [key]: value }));

  return (
    <form
      className="grid gap-6"
      onSubmit={(event) => {
        event.preventDefault();
        start(async () => {
          const result = await answer(answers, share);
          if (!result.ok) {
            setProblem(result.message ?? common("unknownError"));
            return;
          }
          toast({ title: t("sent"), tone: "success" });
          router.push("/");
        });
      }}
    >
      {questions.map((question) => {
        const label = locale === "en" && question.text_en ? question.text_en : question.text_fa;
        if (question.type === "text") {
          return (
            <Field key={question.id} label={label} optional={!question.required}>
              <Textarea
                rows={3}
                value={String(answers[question.id] ?? "")}
                onChange={(e) => set(question.id, e.target.value)}
              />
            </Field>
          );
        }
        const options =
          question.type === "scale"
            ? [1, 2, 3, 4, 5].map((n) => ({ value: String(n), label: t("scale", { value: n }) }))
            : (question.options ?? []).map((o) => ({ value: o, label: o }));
        return (
          <fieldset key={question.id} className="grid gap-2">
            <legend className="mb-2 text-sm font-medium">{label}</legend>
            <RadioGroup
              options={options}
              variant={question.type === "scale" ? "list" : "cards"}
              value={answers[question.id] === undefined ? "" : String(answers[question.id])}
              onValueChange={(value) => set(question.id, question.type === "scale" ? Number(value) : value)}
              className={question.type === "scale" ? "flex-row flex-wrap" : undefined}
              aria-label={label}
            />
          </fieldset>
        );
      })}
      <div className="flex items-start gap-3">
        <Checkbox id="share" checked={share} onCheckedChange={(value) => setShare(value === true)} />
        <Label htmlFor="share" className="leading-6">
          {t("share")}
        </Label>
      </div>
      {problem ? (
        <p role="alert" className="text-sm text-danger-fg">
          {problem}
        </p>
      ) : null}
      <Button type="submit" block loading={pending} disabled={missing}>
        {t("submit")}
      </Button>
    </form>
  );
}
