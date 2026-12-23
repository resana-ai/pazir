"use client";

import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@resana/ui/dialog";
import { Field } from "@resana/ui/field";
import { Input, Textarea } from "@resana/ui/input";
import { toast } from "@resana/ui/toast";
import { FilePlus2, Pencil, ScrollText, X } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState, useTransition } from "react";
import { Refine } from "@/components/refine";
import type { ActionResult } from "@/lib/action-result";
import { type LetterKind, PLACEHOLDERS } from "@/lib/letters";
import { type FormAction, FormError, useActionForm } from "./form-kit";

/**
 * Write the organisation's own wording of a letter (a new draft) or edit a draft. Approval stays
 * with the legal reviewer; until then issued letters keep using the approved or base text.
 */
export function LetterDialog({
  action,
  kind,
  editing = false,
  title,
  body,
}: {
  /** Creates a draft, or saves the draft being edited (the page binds its id and version). */
  action: FormAction;
  kind: LetterKind;
  /** Editing a draft; otherwise the dialog writes a new draft from `title` and `body`. */
  editing?: boolean;
  title: string;
  body: string;
}) {
  const t = useTranslations("letters");
  const common = useTranslations("common");
  const [open, setOpen] = useState(false);
  const { state, submit, pending, error } = useActionForm(action, editing ? t("saved") : t("created"), () =>
    setOpen(false),
  );
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button type="button" variant={editing ? "ghost" : "outline"} size="sm">
          {editing ? <Pencil aria-hidden /> : <FilePlus2 aria-hidden />}
          {editing ? t("edit") : t("write")}
        </Button>
      </DialogTrigger>
      <DialogContent size="lg">
        <DialogHeader>
          <DialogTitle>{editing ? t("editTitle") : t("writeTitle")}</DialogTitle>
          <DialogDescription>{t("writeHint")}</DialogDescription>
        </DialogHeader>
        <form action={submit} className="grid gap-4">
          <FormError state={state} />
          <input type="hidden" name="kind" value={kind} />
          <Field label={t("fieldTitle")} error={error("title")} required>
            <Input name="title" defaultValue={title} required maxLength={200} dir="rtl" />
          </Field>
          <Field
            label={t("fieldBody")}
            hint={t("placeholders", { names: PLACEHOLDERS[kind].map((name) => `{{${name}}}`).join("، ") })}
            error={error("body")}
            required
          >
            <Textarea name="body" defaultValue={body} rows={10} required maxLength={20000} dir="rtl" />
          </Field>
          <Refine
            surface="letter_template"
            field="Template of an employment letter"
            facts={{ kind }}
            actions={["clearer", "shorten", "formal", "fix"]}
            target="body"
          />
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => setOpen(false)}>
              <X aria-hidden />
              {common("cancel")}
            </Button>
            <Button type="submit" loading={pending}>
              {common("save")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

/**
 * The probation outcome letter: HR issues it once a decision is recorded; the API renders it from
 * the current template, keeps the PDF and publishes it to the new hire's portal and email. The
 * PDF is part of the personnel file, which HR downloads here.
 */
export function LetterPanel({
  issueLetter,
  hireId,
  issued,
  canIssue,
}: {
  /** Issues the review's letter (the page binds the review). */
  issueLetter: () => Promise<ActionResult>;
  hireId: string;
  issued: boolean;
  canIssue: boolean;
}) {
  const t = useTranslations("letters");
  const common = useTranslations("common");
  const [html, setHtml] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [pending, start] = useTransition();
  const issue = () =>
    start(async () => {
      const result = await issueLetter();
      if (!result.ok) {
        setProblem(result.message ?? common("unknownError"));
        return;
      }
      setProblem(null);
      setHtml(typeof result.data?.body_html === "string" ? result.data.body_html : "");
      toast({ title: t("issued"), tone: "success" });
    });
  return (
    <div className="grid gap-4">
      {problem ? (
        <Alert tone="danger" role="alert">
          {problem}
        </Alert>
      ) : null}
      {html ? (
        // rendered by the API from the current template; every value is escaped there
        <article
          aria-label={t("issuedTitle")}
          className="prose-contract rounded-control bg-sunken p-4 text-sm leading-7"
          dangerouslySetInnerHTML={{ __html: html }}
        />
      ) : null}
      {issued || html !== null ? (
        <Alert tone="success" title={t("issuedTitle")}>
          {t("issuedBody")}{" "}
          <a href={`/api/new-hires/${hireId}/export`} download className="font-medium underline underline-offset-4">
            {t("personnelFile")}
          </a>
        </Alert>
      ) : canIssue ? (
        <>
          <p className="text-sm text-muted">{t("issueHint")}</p>
          <Button variant="product" onClick={issue} loading={pending} className="justify-self-start">
            <ScrollText aria-hidden /> {t("issue")}
          </Button>
        </>
      ) : (
        <p className="text-sm text-muted">{t("notIssued")}</p>
      )}
    </div>
  );
}
