"use client";

import { Coins, TriangleAlert } from "lucide-react";
import { useLocale } from "next-intl";
import { useEffect, useRef, useState } from "react";
import { payProblem, readToman, tomanWords } from "@/lib/toman";

const PROBLEM = {
  low: {
    fa: "این مبلغ خیلی کم است. مبلغ را کامل و به تومان بنویسید؛ مثلاً ۲۵ میلیون تومان یعنی ۲۵۰۰۰۰۰۰.",
    en: "This is very low. Write the full amount in toman: 25 million toman is 25000000.",
  },
  high: {
    fa: "این مبلغ خیلی زیاد است. شاید به ریال نوشته شده باشد. اگر درست است، ادامه دهید.",
    en: "This is very high. It may be in rials. If it is right, carry on.",
  },
} as const;

/** Says the typed monthly wage in words and warns about an unlikely one. It never stops the form. */
export function WageNote({ name }: { name: string }) {
  const locale = useLocale() === "fa" ? "fa" : "en";
  const place = useRef<HTMLDivElement>(null);
  const [toman, setToman] = useState(0);

  useEffect(() => {
    const form = place.current?.closest("form");
    if (!form) return;
    const read = () => setToman(readToman(String(new FormData(form).get(name) ?? "")));
    read();
    form.addEventListener("input", read);
    return () => form.removeEventListener("input", read);
  }, [name]);

  const problem = toman ? payProblem(toman, toman) : null;
  return (
    <div ref={place} aria-live="polite" className="col-span-full flex flex-col gap-1 text-sm">
      {toman ? (
        <p className="flex items-center gap-2 text-muted">
          <Coins className="size-4 shrink-0" aria-hidden />
          {tomanWords(toman, toman, locale)}
        </p>
      ) : null}
      {problem === "low" || problem === "high" ? (
        <p className="flex items-start gap-2 font-medium">
          <TriangleAlert className="mt-0.5 size-4 shrink-0" aria-hidden />
          {PROBLEM[problem][locale]}
        </p>
      ) : null}
    </div>
  );
}
