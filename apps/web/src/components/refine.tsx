"use client";

import { RefineText, type RefineAction } from "@resana/ui/refine";
import { useLocale } from "next-intl";
import { useRef, useState } from "react";
import { lostVariables } from "@/lib/refine-variables";

type Props = {
  surface: string;
  field: string;
  facts?: Record<string, unknown>;
  actions?: RefineAction[];
} & ({ value: string; maxLength?: number; onChange: (text: string) => void } | { target: string });

export function Refine({ surface, field, facts, actions, ...source }: Props) {
  const locale = useLocale() === "fa" ? "fa" : "en";
  const holder = useRef<HTMLDivElement>(null);
  const [lost, setLost] = useState<string[]>([]);

  function control() {
    if (!("target" in source)) return null;
    const found = holder.current?.closest("form")?.elements.namedItem(source.target);
    return found instanceof HTMLTextAreaElement || found instanceof HTMLInputElement ? found : null;
  }

  function read() {
    return "target" in source ? (control()?.value ?? "") : source.value;
  }

  function write(text: string): false | void | "field-unavailable" | "field-limit" {
    const missing = lostVariables(read(), text);
    setLost(missing);
    if (missing.length) return false;
    if (!("target" in source)) {
      source.onChange(text);
      return;
    }
    const found = control();
    if (!found || found.matches(":disabled") || found.readOnly) return "field-unavailable";
    if (found.hasAttribute("maxlength") && found.maxLength >= 0 && text.length > found.maxLength) {
      return "field-limit";
    }
    const setter = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(found), "value")?.set;
    if (!setter) return "field-unavailable";
    setter.call(found, text);
    found.dispatchEvent(new Event("input", { bubbles: true }));
  }

  return (
    <div ref={holder}>
      <RefineText
        product="pazira"
        surface={surface}
        locale={locale}
        field={field}
        facts={facts}
        actions={actions}
        endpoint="/api/copilot"
        {...("maxLength" in source ? { maxLength: source.maxLength } : {})}
        read={read}
        write={write}
      />
      {lost.length ? (
        <p role="alert" className="mt-2 text-sm">
          {locale === "fa"
            ? "متن جدید این بخش‌ها را نداشت و جایگزین نشد: "
            : "The new text lost these variables, so yours was kept: "}
          <bdi dir="ltr">{lost.join(", ")}</bdi>
        </p>
      ) : null}
    </div>
  );
}
