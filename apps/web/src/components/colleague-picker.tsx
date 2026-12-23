"use client";

import { Field } from "@resana/ui/field";
import { Input } from "@resana/ui/input";
import { NativeSelect } from "@resana/ui/select";
import { useLocale } from "next-intl";
import { useId, useState } from "react";

type Option = { value: string; label: string };
type Props = {
  members: Option[];
  label: string;
  nobody: string;
  name: string;
  error?: string;
  hint?: string;
  unavailable?: boolean;
};

function normalized(value: string) {
  return value
    .normalize("NFKC")
    .replace(/[\u064a\u0649]/g, "ی")
    .replace(/ك/g, "ک")
    .replace(/[۰-۹]/g, (c) => String(c.charCodeAt(0) - 1776))
    .replace(/[٠-٩]/g, (c) => String(c.charCodeAt(0) - 1632))
    .replace(/[\u200c\u200d\s]+/g, " ")
    .trim()
    .toLowerCase();
}

export function ColleaguePicker({ members, label, nobody, name, error, hint, unavailable }: Props) {
  const fa = useLocale() === "fa";
  const [filter, setFilter] = useState("");
  const [selected, setSelected] = useState("");
  const searchId = useId();
  const terms = normalized(filter).split(" ");
  const matched = members.filter((person) => terms.every((term) => normalized(person.label).includes(term)));
  const counts = new Map<string, number>();
  for (const person of members) {
    const key = normalized(person.label);
    counts.set(key, (counts.get(key) ?? 0) + 1);
  }
  const ambiguous = (option: Option) => (counts.get(normalized(option.label)) ?? 0) > 1;
  const placeholder = fa ? "نام، تیم یا کد پرسنلی" : "Name, team or employee code";
  return (
    <div className="grid min-w-0 content-start gap-2">
      {members.length > 8 && (
        <div className="grid gap-1.5">
          <label className="text-sm font-medium" htmlFor={searchId}>
            {fa ? "جست‌وجو در فهرست" : "Search"} · {label}
          </label>
          <Input
            id={searchId}
            type="search"
            autoComplete="off"
            placeholder={placeholder}
            onChange={(event) => {
              setFilter(event.target.value);
              setSelected("");
            }}
            value={filter}
          />
          <span className="text-xs text-muted" role="status">
            {matched.length.toLocaleString(fa ? "fa-IR" : "en")} {fa ? "همکار" : "colleagues"}
          </span>
        </div>
      )}
      <Field label={label} hint={hint} error={error} optional>
        <NativeSelect name={name} value={selected} onChange={(e) => setSelected(e.target.value)}>
          <option value="">{nobody}</option>
          {matched.map((person) => (
            <option key={person.value} value={person.value} disabled={ambiguous(person)}>
              {person.label}
            </option>
          ))}
        </NativeSelect>
      </Field>
      {selected && (
        <span className="text-sm text-muted [overflow-wrap:anywhere]" dir="auto">
          {matched.find((person) => person.value === selected)?.label}
        </span>
      )}
      {unavailable && (
        <p role="alert" className="text-sm">
          {fa ? "فهرست بارگذاری نشد. صفحه را تازه کنید." : "Directory unavailable. Refresh to try again."}
        </p>
      )}
      {matched.some(ambiguous) && (
        <p className="text-xs text-muted">
          {fa
            ? "برای افراد کاملاً هم‌نام، ابتدا کد پرسنلی یا عنوان متمایز ثبت کنید."
            : "Identical entries need a distinct job title or employee code before selection."}
        </p>
      )}
    </div>
  );
}
