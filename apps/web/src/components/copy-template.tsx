"use client";

import { Button } from "@resana/ui/button";
import { Copy } from "lucide-react";
import { useTranslations } from "next-intl";
import { Link } from "@/i18n/navigation";
import { type FormAction, useActionForm } from "./form-kit";

export function CopyTemplate({ action }: { action: FormAction }) {
  const t = useTranslations("templates.copy");
  const { state, pending, submit } = useActionForm(action, t("created"));
  const limit = state.code === "plan-limit-reached" || state.code === "plan_limit_reached";
  const locked = state.code === "access" || state.code === "forbidden";
  const id = state.data?.id;
  const version = state.data?.version;
  return (
    <div className="mb-5 flex flex-wrap items-center gap-4 rounded-xl border border-line p-4">
      <p className="min-w-0 flex-1 basis-64 text-sm leading-6">{t("hint")}</p>
      {state.ok && typeof id === "string" && typeof version === "string" ? (
        <Button asChild variant="outline">
          <Link href={`/templates/${encodeURIComponent(id)}/versions/${encodeURIComponent(version)}`}>{t("open")}</Link>
        </Button>
      ) : (
        <form action={submit} className="max-w-full">
          <Button type="submit" variant="outline" loading={pending} disabled={pending || limit || locked}>
            <Copy aria-hidden className="size-4 shrink-0" />
            {t("create")}
          </Button>
        </form>
      )}
      {!state.ok && state.code ? (
        <p role="alert" className="w-full text-sm leading-6">
          {t(limit ? "limit" : locked ? "access" : state.code === "unconfirmed" ? "retry" : "check")}
        </p>
      ) : null}
    </div>
  );
}
