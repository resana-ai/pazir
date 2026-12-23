"use client";

import { Button } from "@resana/ui/button";
import { localizeDigits } from "@resana/ui/format";
import { RefreshCw, UsersRound } from "lucide-react";
import { useRouter } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { useTransition } from "react";

export function TemplateReviewProgress({
  received,
  mine,
  pending,
}: {
  received: number;
  mine: boolean;
  pending: boolean;
}) {
  const router = useRouter();
  const locale = useLocale() as "fa" | "en";
  const t = useTranslations("templates.review");
  const [refreshing, start] = useTransition();
  const label = t("progress", {
    received: localizeDigits(received, locale),
    required: localizeDigits(2, locale),
  });
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line p-4">
      <div role="status" className="min-w-0 flex-1 basis-60">
        <span className="flex items-center gap-2 font-medium">
          <UsersRound aria-hidden className="size-4 shrink-0" /> {label}
        </span>
        {pending ? <p className="mt-1 text-sm text-muted">{t(mine ? "waiting" : "independent")}</p> : null}
      </div>
      {pending ? (
        <Button
          type="button"
          variant="outline"
          size="sm"
          loading={refreshing}
          onClick={() => start(() => router.refresh())}
        >
          <RefreshCw aria-hidden /> {t("refresh")}
        </Button>
      ) : null}
    </div>
  );
}
