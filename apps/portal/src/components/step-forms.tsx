"use client";

import { Button } from "@resana/ui/button";
import { Field } from "@resana/ui/field";
import { Input, Textarea } from "@resana/ui/input";
import { useTranslations } from "next-intl";
import { useRouter } from "@/i18n/navigation";
import { type FormAction, FormError, useActionForm } from "./action-kit";

export type ProfileValues = Partial<
  Record<"name_on_card" | "father_name" | "national_id" | "birth_date" | "address" | "postal_code", string | null>
> & { emergency_contact?: { name?: string; phone?: string } | null };

/** Personal details for the contract and the insurance list; each field says why it is asked. */
export function ProfileForm({
  action,
  values,
  purposes,
}: {
  action: FormAction;
  values: ProfileValues;
  purposes: Record<string, string>;
}) {
  const t = useTranslations("profile");
  const common = useTranslations("common");
  const router = useRouter();
  const { state, submit, pending, error } = useActionForm(action, t("saved"), () => router.push("/"));
  const field = (name: keyof ProfileValues & string, label: string, props: Record<string, unknown> = {}) => (
    <Field label={label} hint={purposes[name]} error={error(name)}>
      <Input name={name} defaultValue={(values[name] as string | null | undefined) ?? ""} {...props} />
    </Field>
  );
  return (
    <form action={submit} className="grid gap-4" noValidate>
      <FormError state={state} />
      {field("name_on_card", t("nameOnCard"), { autoComplete: "name" })}
      {field("father_name", t("fatherName"))}
      {field("national_id", t("nationalId"), { inputMode: "numeric", ltr: true, maxLength: 10 })}
      {field("birth_date", t("birthDate"), { type: "date", ltr: true })}
      <Field label={t("address")} hint={purposes.address} error={error("address")}>
        <Textarea name="address" rows={2} defaultValue={values.address ?? ""} autoComplete="street-address" />
      </Field>
      {field("postal_code", t("postalCode"), { inputMode: "numeric", ltr: true, maxLength: 10 })}
      <Field label={t("emergencyName")} optional>
        <Input name="emergency_name" defaultValue={values.emergency_contact?.name ?? ""} />
      </Field>
      <Field label={t("emergencyPhone")} optional>
        <Input name="emergency_phone" type="tel" defaultValue={values.emergency_contact?.phone ?? ""} />
      </Field>
      <Button type="submit" block loading={pending}>
        {common("save")}
      </Button>
    </form>
  );
}

export function BankForm({ action, current }: { action: FormAction; current?: string | null }) {
  const t = useTranslations("bank");
  const common = useTranslations("common");
  const router = useRouter();
  const { state, submit, pending, error } = useActionForm(action, t("saved"), () => router.push("/"));
  return (
    <form action={submit} className="grid gap-4" noValidate>
      <FormError state={state} />
      {current ? (
        <p className="num-latin text-sm text-muted" dir="ltr">
          {t("current", { sheba: current })}
        </p>
      ) : null}
      <Field label={t("sheba")} hint={t("shebaHint")} error={error("sheba")} required>
        <Input name="sheba" placeholder="IR00 0000 0000 0000 0000 0000 00" ltr autoComplete="off" required />
      </Field>
      <Field label={t("holder")} optional>
        <Input name="holder_name" />
      </Field>
      <Button type="submit" block loading={pending}>
        {common("save")}
      </Button>
    </form>
  );
}
