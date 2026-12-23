"use client";

import { DatePicker } from "@resana/ui/date-picker";
import { type ComponentProps, useState } from "react";

type Wiring = Pick<
  ComponentProps<typeof DatePicker>,
  "id" | "aria-describedby" | "aria-invalid" | "aria-required" | "min" | "max" | "clearable"
>;

/** The Persian date picker as a plain form field: a hidden input carries the ISO date. */
export function DateInput({ defaultValue, ...props }: Wiring & { name: string; defaultValue?: string }) {
  const [value, setValue] = useState<string | null>(defaultValue || null);
  return <DatePicker {...props} value={value} onChange={setValue} />;
}
