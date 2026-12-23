"use client";

import { ArrowUpRight, PanelsTopLeft } from "lucide-react";
import { useState } from "react";
import { reviewHref } from "@/lib/copilot-link";

type Props = {
  endpoint: string | null;
  org?: string | null;
  locale: string;
  options: { value: string; name: string }[];
};

/** Only user navigation is allowed here. Core requires a separate review and run. */
export function CopilotWorkflows({ endpoint, org, locale, options }: Props) {
  const fa = locale === "fa";
  const [selected, setSelected] = useState("");
  const choice = options.find(({ value }) => value === selected)?.value;
  const primary = reviewHref(endpoint, org, locale, "onboarding_preview", choice);
  const secondary = reviewHref(endpoint, org, locale, "first_week");
  if (!primary || !secondary) return null;
  const action =
    "inline-flex items-center justify-between gap-2 rounded-lg border border-line px-3 py-2 text-sm hover:bg-surface focus-visible:outline-2";
  return (
    <section aria-label="Resana Copilot" className="flex flex-wrap items-center gap-3 border-y border-line py-4">
      <div className="min-w-0 grow basis-64">
        <h2 className="flex items-center gap-2 text-sm font-semibold">
          <PanelsTopLeft size={17} strokeWidth={1.5} aria-hidden />
          {fa ? "بررسی برنامهٔ ورود با دستیار رسانا" : "Onboarding review with Resana Copilot"}
        </h2>
        <p className="mt-1 text-xs leading-6 text-muted">
          {fa
            ? "برای هفتهٔ اول، شناسهٔ تازه‌وارد را در هسته وارد کنید. وضعیت و برنامه را پیش از اجرا مرور کنید."
            : "Enter the hire ID in Core for week one. Review the status and agenda steps before running."}
        </p>
      </div>
      {options.length > 0 && (
        <label className="grid min-w-0 gap-1 text-xs text-muted">
          {fa ? "الگوی ورود" : "Onboarding template"}
          <select
            className="max-w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm text-foreground sm:max-w-60"
            value={choice ?? ""}
            onChange={(event) => setSelected(event.target.value)}
          >
            <option value="">{fa ? "ورود در هسته" : "Enter in Core"}</option>
            {options.map(({ value, name }) => (
              <option key={value} value={value}>
                {name}
              </option>
            ))}
          </select>
        </label>
      )}
      <div className="flex flex-wrap gap-2">
        <a className={action} href={primary} target="_blank" rel="noopener noreferrer">
          {fa ? "پیش‌نمایش الگو" : "Preview template"}
          <ArrowUpRight size={15} aria-hidden />
        </a>
        <a className={action} href={secondary} target="_blank" rel="noopener noreferrer">
          {fa ? "بررسی هفتهٔ اول" : "Check week one"}
          <ArrowUpRight size={15} aria-hidden />
        </a>
      </div>
    </section>
  );
}
