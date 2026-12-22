import { Badge } from "@resana/ui/badge";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@resana/ui/card";
import { localizeDigits } from "@resana/ui/format";
import { PageHeader } from "@resana/ui/page-header";
import { SkeletonCards } from "@resana/ui/skeleton";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { ActionButton } from "@/components/action-button";
import { Day } from "@/components/day";
import { LetterBody } from "@/components/letter-body";
import { LetterDialog } from "@/components/letter-forms";
import { TemplateStatus } from "@/components/status";
import { createLetterTemplate, setLetterStatus, updateLetterTemplate } from "@/lib/actions";
import { api } from "@/lib/api/client";
import { load } from "@/lib/data";
import { LETTER_KINDS, lettersOfKind } from "@/lib/letters";
import { getMe, roles } from "@/lib/session";

type Props = { params: Promise<{ locale: string }> };

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "letters" });
  return { title: t("title") };
}

/** «قالب نامه»: welcome, probation outcome and equipment letters, with the same legal review. */
async function Letters() {
  const t = await getTranslations("letters");
  const locale = (await getLocale()) as "fa" | "en";
  const [list, me] = await Promise.all([load((await api()).GET("/v1/letter-templates")), getMe()]);
  const role = me ? roles(me) : { hr: false, legal: false };
  return (
    <ul className="grid gap-6 xl:grid-cols-2">
      {LETTER_KINDS.map((kind) => {
        const { own, base, inUse, open } = lettersOfKind(list.items, kind);
        const source = inUse ?? { title: "", body: "" };
        return (
          <li key={kind}>
            <Card className="h-full">
              <CardHeader className="gap-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <CardTitle>{t(`kinds.${kind}`)}</CardTitle>
                  {inUse ? (
                    <Badge tone={inUse.base ? "product" : "success"}>
                      {inUse.base ? t("inUseBase") : t("inUseOwn", { number: localizeDigits(inUse.number, locale) })}
                    </Badge>
                  ) : null}
                </div>
                <CardDescription>{t(`purpose.${kind}`)}</CardDescription>
              </CardHeader>
              <CardContent className="pt-0">
                <ul className="grid gap-3">
                  {[...own, ...(base ? [base] : [])].map((letter) => (
                    <li key={letter.id} className="grid gap-2 rounded-control border border-line p-3">
                      <div className="flex flex-wrap items-center gap-2">
                        <p className="font-medium" dir="rtl" lang="fa">
                          {letter.title}
                        </p>
                        <Badge tone="outline">
                          {letter.base ? t("base") : t("own", { number: localizeDigits(letter.number, locale) })}
                        </Badge>
                        <TemplateStatus base={letter.base} value={letter.status} />
                        {letter.base ? <span className="text-xs text-muted">{t("notReviewed")}</span> : null}
                        {typeof letter.legal_review?.at === "string" ? (
                          <span className="text-xs text-muted">
                            {t("reviewedOn")} <Day value={letter.legal_review.at} />
                          </span>
                        ) : null}
                      </div>
                      <details className="text-sm">
                        <summary className="cursor-pointer text-muted">{t("showText")}</summary>
                        <div className="mt-2 rounded-control bg-sunken p-3">
                          <LetterBody body={letter.body} />
                        </div>
                      </details>
                      {letter.base ? null : (
                        <div className="flex flex-wrap gap-2">
                          {letter.status === "draft" && role.hr ? (
                            <>
                              <LetterDialog
                                action={updateLetterTemplate.bind(null, letter.id, letter.version)}
                                kind={kind}
                                editing
                                title={letter.title}
                                body={letter.body}
                              />
                              <ActionButton
                                action={setLetterStatus.bind(null, letter.id, letter.version, "in_review")}
                                label={t("submit")}
                                success={t("submitted")}
                                variant="product"
                              />
                            </>
                          ) : null}
                          {letter.status === "in_review" && role.legal ? (
                            <>
                              <ActionButton
                                action={setLetterStatus.bind(null, letter.id, letter.version, "approved")}
                                label={t("approve")}
                                success={t("approved")}
                                variant="product"
                              />
                              <ActionButton
                                action={setLetterStatus.bind(null, letter.id, letter.version, "draft")}
                                label={t("sendBack")}
                                success={t("sentBack")}
                                variant="ghost"
                              />
                            </>
                          ) : null}
                        </div>
                      )}
                    </li>
                  ))}
                </ul>
              </CardContent>
              {role.hr && !open ? (
                <CardFooter>
                  <LetterDialog action={createLetterTemplate} kind={kind} title={source.title} body={source.body} />
                </CardFooter>
              ) : null}
            </Card>
          </li>
        );
      })}
    </ul>
  );
}

export default async function LettersPage({ params }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("letters");
  return (
    <>
      <PageHeader title={t("title")} description={t("description")} />
      <Suspense fallback={<SkeletonCards count={4} label={t("loading")} />}>
        <Letters />
      </Suspense>
    </>
  );
}
