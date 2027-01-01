"use client";

import { Button } from "@resana/ui/button";
import { Field } from "@resana/ui/field";
import { Input, Textarea } from "@resana/ui/input";
import { NativeSelect } from "@resana/ui/select";
import { useTranslations } from "next-intl";
import { type ReactNode, useRef, useState } from "react";
import { Refine } from "@/components/refine";
import { insuranceDay } from "@/lib/form";
import type { MemberOption } from "@/lib/members";
import { wageRials } from "@/lib/toman";
import { type FormAction, FormError, useActionForm } from "./form-kit";
import type { Option } from "./hire-form";
import { WageNote } from "./wage-note";

/** Build a contract from an approved template version; the wage is typed in Toman. */
export function ContractForm({ action, versions }: { action: FormAction; versions: Option[] }) {
  const t = useTranslations("hire.contract");
  const { state, submit, pending, error } = useActionForm(action, t("create"));
  const input = useRef<HTMLInputElement>(null);
  const [wage, setWage] = useState("");
  const [invalid, setInvalid] = useState(false);
  const amount = wageRials(wage);
  return (
    <form
      action={submit}
      className="grid gap-4 sm:grid-cols-[2fr_1fr_auto] sm:items-end"
      onReset={(event) => event.preventDefault()}
      onSubmit={(event) => {
        if (amount !== null) return;
        event.preventDefault();
        setInvalid(true);
        input.current?.focus();
      }}
    >
      <div className="sm:col-span-3">
        <FormError state={state} />
      </div>
      <Field label={t("template")} error={error("template_version_id")} required>
        <NativeSelect name="template_version_id" defaultValue={versions[0]?.value}>
          {versions.map((v) => (
            <option key={v.value} value={v.value}>
              {v.label}
            </option>
          ))}
        </NativeSelect>
      </Field>
      <Field label={t("wage")} error={invalid ? t("invalidWage") : error("monthly_wage")} required>
        <Input
          ref={input}
          name="monthly_wage"
          inputMode="decimal"
          placeholder="18,000,000"
          value={wage}
          onChange={(event) => {
            setWage(event.target.value);
            setInvalid(false);
          }}
          required
          ltr
        />
      </Field>
      <Button type="submit" variant="product" loading={pending}>
        {t("create")}
      </Button>
      <WageNote amount={amount} />
    </form>
  );
}

export function EquipmentForm({ action }: { action: FormAction }) {
  const t = useTranslations("hire.equipment");
  const kinds = useTranslations("status.equipmentKind");
  const { state, submit, pending, error } = useActionForm(action, t("added"));
  return (
    <form action={submit} className="grid gap-4 sm:grid-cols-[1fr_2fr_1fr_auto] sm:items-end">
      <div className="sm:col-span-4">
        <FormError state={state} />
      </div>
      <Field label={t("kind")}>
        <NativeSelect name="kind" defaultValue="laptop">
          {(["laptop", "phone", "sim_card", "access_card", "uniform", "other"] as const).map((kind) => (
            <option key={kind} value={kind}>
              {kinds(kind)}
            </option>
          ))}
        </NativeSelect>
      </Field>
      <Field label={t("description")} error={error("description")} required>
        <Input name="description" required maxLength={200} />
      </Field>
      <Field label={t("serial")} optional>
        <Input name="serial_no" ltr maxLength={80} />
      </Field>
      <Button type="submit" variant="outline" loading={pending}>
        {t("add")}
      </Button>
    </form>
  );
}

export interface ProbationValues {
  goals: string;
  progress: string;
  evidence: string;
  strengths: string;
  concerns: string;
  recommendation?: string | null;
}

/**
 * The evaluation form; the page binds the version it read, saved with If-Match so two evaluators
 * never overwrite each other.
 */
export function ProbationFormCard({ action, values }: { action: FormAction; values: ProbationValues }) {
  const t = useTranslations("probation");
  const decisions = useTranslations("status.decision");
  const common = useTranslations("common");
  const { state, submit, pending } = useActionForm(action, common("saved"));
  const fields = ["goals", "progress", "evidence", "strengths", "concerns"] as const;
  return (
    <form action={submit} className="grid gap-4">
      {state.code === "version_conflict" ? null : <FormError state={state} />}
      {state.code === "version_conflict" ? <p className="text-sm text-danger-fg">{t("conflict")}</p> : null}
      {fields.map((name) => (
        <Field key={name} label={t(name)}>
          <Textarea name={name} rows={3} defaultValue={values[name]} maxLength={4000} />
        </Field>
      ))}
      <Field label={t("recommendation")} optional>
        <NativeSelect name="recommendation" defaultValue={values.recommendation ?? ""}>
          <option value="">—</option>
          {(["confirm", "not_confirm", "extend"] as const).map((d) => (
            <option key={d} value={d}>
              {decisions(d)}
            </option>
          ))}
        </NativeSelect>
      </Field>
      <div className="flex justify-end">
        <Button type="submit" variant="outline" loading={pending}>
          {t("saveForm")}
        </Button>
      </div>
    </form>
  );
}

export interface EmployerValues {
  legal_name?: string;
  national_company_id?: string;
  registration_no?: string;
  address?: string;
  workplaces?: { id: string; name: string; address?: string | null }[];
  it_user_id?: string | null;
  insurance_task_due_day?: number | null;
}

export function EmployerForm({
  action,
  values,
  members,
}: {
  action: FormAction;
  values: EmployerValues;
  members: MemberOption[];
}) {
  const t = useTranslations("settings");
  const common = useTranslations("common");
  const { state, submit, pending, error } = useActionForm(action, t("saved"));
  const day = useRef<HTMLInputElement>(null);
  const [invalid, setInvalid] = useState(false);
  return (
    <form
      action={submit}
      className="grid gap-4 sm:grid-cols-2"
      onReset={(event) => event.preventDefault()}
      onSubmit={(event) => {
        if (insuranceDay(new FormData(event.currentTarget)) !== undefined) return;
        event.preventDefault();
        setInvalid(true);
        day.current?.focus();
      }}
    >
      <div className="sm:col-span-2">
        <FormError state={state} />
      </div>
      {/* the section is replaced as a whole: keep the workplaces this form does not edit */}
      <input type="hidden" name="workplaces" value={JSON.stringify(values.workplaces ?? [])} />
      <Field label={t("legalName")} error={error("legal_name")} required>
        <Input name="legal_name" defaultValue={values.legal_name ?? ""} required />
      </Field>
      <Field label={t("nationalCompanyId")} error={error("national_company_id")}>
        <Input name="national_company_id" defaultValue={values.national_company_id ?? ""} inputMode="numeric" ltr />
      </Field>
      <Field label={t("registrationNo")}>
        <Input name="registration_no" defaultValue={values.registration_no ?? ""} />
      </Field>
      <Field label={t("itUser")} hint={t("itUserHint")} optional>
        <NativeSelect name="it_user_id" defaultValue={values.it_user_id ?? ""}>
          <option value="">{common("nobody")}</option>
          {/* someone who has left the organisation stays selected until HR picks another person */}
          {values.it_user_id && !members.some((member) => member.value === values.it_user_id) ? (
            <option value={values.it_user_id}>{values.it_user_id}</option>
          ) : null}
          {members.map((member) => (
            <option key={member.value} value={member.value}>
              {member.label}
            </option>
          ))}
        </NativeSelect>
      </Field>
      <Field label={t("address")} className="sm:col-span-2">
        <Textarea name="address" rows={2} defaultValue={values.address ?? ""} />
      </Field>
      <Field
        label={t("insuranceDay")}
        error={invalid ? t("invalidInsuranceDay") : error("insurance_task_due_day")}
        optional
      >
        <Input
          ref={day}
          name="insurance_task_due_day"
          inputMode="numeric"
          defaultValue={values.insurance_task_due_day ?? ""}
          onChange={() => setInvalid(false)}
          ltr
        />
      </Field>
      <div className="flex items-end justify-end">
        <Button type="submit" loading={pending}>
          {common("save")}
        </Button>
      </div>
    </form>
  );
}

export function PortalForm({
  action,
  values,
  draftFa,
  draftEn,
}: {
  action: FormAction;
  values: { welcome_fa?: string; welcome_en?: string; hr_contact?: string };
  /** "Draft with AI" for each welcome note, when the server says AI is there. */
  draftFa?: ReactNode;
  draftEn?: ReactNode;
}) {
  const t = useTranslations("settings");
  const common = useTranslations("common");
  const { state, submit, pending } = useActionForm(action, t("saved"));
  return (
    <form action={submit} className="grid gap-4">
      <FormError state={state} />
      <Field label={t("welcomeFa")}>
        <Textarea name="welcome_fa" rows={3} defaultValue={values.welcome_fa ?? ""} maxLength={1000} />
      </Field>
      {draftFa}
      <Refine
        surface="welcome_fa"
        field="Persian welcome note in the new hire's portal"
        actions={["clearer", "shorten", "friendly", "fix"]}
        target="welcome_fa"
      />
      <Field label={t("welcomeEn")} optional>
        <Textarea name="welcome_en" rows={2} defaultValue={values.welcome_en ?? ""} maxLength={1000} dir="ltr" />
      </Field>
      {draftEn}
      <Refine
        surface="welcome_en"
        field="English welcome note in the new hire's portal"
        actions={["clearer", "shorten", "friendly", "fix"]}
        target="welcome_en"
      />
      <Field label={t("hrContact")}>
        <Input name="hr_contact" defaultValue={values.hr_contact ?? ""} maxLength={200} />
      </Field>
      <div className="flex justify-end">
        <Button type="submit" loading={pending}>
          {common("save")}
        </Button>
      </div>
    </form>
  );
}
