"use client";

import { useTranslations } from "next-intl";

/** Use the layout's locale so this copy is present before the invitation code and session resolve. */
export function InvitationIntro() {
  const t = useTranslations("claim");
  return (
    <>
      <h1 className="text-xl font-bold">{t("title")}</h1>
      <p className="text-sm leading-7 text-muted">{t("body")}</p>
    </>
  );
}
