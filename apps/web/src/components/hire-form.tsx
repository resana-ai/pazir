"use client";

import { Button } from "@resana/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { Field } from "@resana/ui/field";
import { Input } from "@resana/ui/input";
import { NativeSelect } from "@resana/ui/select";
import { Briefcase, UserRound } from "lucide-react";
import { useTranslations } from "next-intl";
import { useRouter } from "@/i18n/navigation";
import { ColleaguePicker } from "./colleague-picker";
import { DateInput } from "@/components/date-input";
import { type FormAction, FormError, useActionForm } from "./form-kit";

export interface Option {
  value: string;
  label: string;
}

/**
 * The new-hire form: the person, then the job; the API checks the mobile and the start date. The
 * manager and the buddy are chosen from the organisation's people by name.
 */
export function HireForm({
  action,
  workplaces,
  members,
  unavailable,
  defaultStart,
}: {
  action: FormAction;
  workplaces: Option[];
  members: Option[];
  unavailable?: boolean;
  defaultStart: string;
}) {
  const t = useTranslations("hireForm");
  const kinds = useTranslations("status.employment");
  const router = useRouter();
  const { state, submit, pending, error } = useActionForm(action, t("created"), (result) => {
    if (typeof result.data?.id === "string") router.push(`/new-hires/${result.data.id}`);
  });
  return (
    <form action={submit} className="grid gap-6" noValidate>
      <FormError state={state} />
      <Card>
        <CardHeader>
          <CardTitle icon={<UserRound aria-hidden />}>{t("person")}</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2">
          <Field label={t("name")} error={error("name_fa")} required>
            <Input name="name_fa" autoComplete="off" required maxLength={120} />
          </Field>
          <Field label={t("mobile")} hint={t("mobileHint")} error={error("mobile")} required>
            <Input name="mobile" type="tel" inputMode="tel" placeholder="0912 345 6789" required />
          </Field>
          <Field label={t("email")} error={error("email")} optional>
            <Input name="email" type="email" />
          </Field>
          <Field label={t("language")}>
            <NativeSelect name="language" defaultValue="fa">
              <option value="fa">فارسی</option>
              <option value="en">English</option>
            </NativeSelect>
          </Field>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle icon={<Briefcase aria-hidden />}>{t("job")}</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2">
          <Field label={t("position")} error={error("position_title")} required>
            <Input name="position_title" required maxLength={120} />
          </Field>
          <Field label={t("department")} error={error("department")} optional>
            <Input name="department" maxLength={120} />
          </Field>
          <Field label={t("workplace")} error={error("workplace_id")} optional>
            <NativeSelect name="workplace_id" defaultValue={workplaces[0]?.value ?? ""}>
              {workplaces.length === 0 ? <option value="">—</option> : null}
              {workplaces.map((w) => (
                <option key={w.value} value={w.value}>
                  {w.label}
                </option>
              ))}
            </NativeSelect>
          </Field>
          <Field label={t("startDate")} error={error("start_date")} required>
            <DateInput name="start_date" defaultValue={defaultStart} clearable={false} />
          </Field>
          <Field label={t("employment")} error={error("employment_kind")}>
            <NativeSelect name="employment_kind" defaultValue="temporary">
              {(["temporary", "permanent", "part_time", "probation"] as const).map((kind) => (
                <option key={kind} value={kind}>
                  {kinds(kind)}
                </option>
              ))}
            </NativeSelect>
          </Field>
          <ColleaguePicker
            label={t("manager")}
            name="manager_user_id"
            error={error("manager_user_id")}
            members={members}
            nobody={t("nobody")}
            unavailable={unavailable}
          />
          <ColleaguePicker
            label={t("buddy")}
            name="buddy_user_id"
            hint={t("buddyHint")}
            error={error("buddy_user_id")}
            members={members}
            nobody={t("nobody")}
            unavailable={unavailable}
          />
        </CardContent>
      </Card>
      <div className="flex justify-end">
        <Button type="submit" loading={pending}>
          {t("submit")}
        </Button>
      </div>
    </form>
  );
}
