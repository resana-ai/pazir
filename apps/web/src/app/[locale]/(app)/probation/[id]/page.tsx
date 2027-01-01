import { Badge } from "@resana/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { PageHeader } from "@resana/ui/page-header";
import { SkeletonCards } from "@resana/ui/skeleton";
import { CircleHelp, FileText, Gavel } from "lucide-react";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { crumbLink } from "@/components/crumbs";
import { Day } from "@/components/day";
import { LetterPanel } from "@/components/letter-forms";
import { ProbationDecision } from "@/components/probation-decision";
import { ProbationFormCard } from "@/components/record-forms";
import { StatusBadge } from "@/components/status";
import { issueProbationLetter, saveProbationForm } from "@/lib/actions";
import { api } from "@/lib/api/client";
import { load } from "@/lib/data";
import { getMe, roles as rolesOf } from "@/lib/session";

type Props = { params: Promise<{ locale: string; id: string }> };

function text(value: unknown): string {
  return typeof value === "string" ? value : "";
}

async function Review({ id }: { id: string }) {
  const t = await getTranslations("probation");
  const decisions = await getTranslations("status.decision");
  const roles = await getTranslations("status.role");
  const locale = (await getLocale()) as "fa" | "en";
  const letters = await getTranslations("letters");
  const [review, me] = await Promise.all([
    load((await api()).GET("/v1/probation-reviews/{review_id}", { params: { path: { review_id: id } } })),
    getMe(),
  ]);
  const hr = me ? rolesOf(me).hr : false;
  const form = review.form as Record<string, unknown>;
  const guidance = review.guidance as Record<string, { fa?: string; en?: string }>;
  const open = review.status === "open" || review.status === "awaiting_decision";
  const proposed = review.votes.find((vote) => vote.decision === "extend")?.extend_until;
  return (
    <div className="grid gap-6 lg:grid-cols-[3fr_2fr]">
      <Card>
        <CardHeader>
          <CardTitle icon={<FileText aria-hidden />}>{t("form")}</CardTitle>
        </CardHeader>
        <CardContent>
          <ProbationFormCard
            action={saveProbationForm.bind(null, review.id, review.version)}
            values={{
              goals: text(form.goals),
              progress: text(form.progress),
              evidence: text(form.evidence),
              strengths: text(form.strengths),
              concerns: text(form.concerns),
              recommendation: review.recommendation,
            }}
          />
        </CardContent>
      </Card>
      <div className="grid content-start gap-6">
        <Card>
          <CardHeader className="flex-row flex-wrap items-center justify-between gap-2">
            <CardTitle icon={<Gavel aria-hidden />}>{t("decision")}</CardTitle>
            <StatusBadge kind="probation" value={review.status} />
          </CardHeader>
          <CardContent className="grid gap-4 text-sm">
            <p>
              {t("due", { date: "" })}
              <Day value={review.due_date} />
            </p>
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-muted">{t("roles")}:</span>
              {review.decision_roles.map((role) => (
                <Badge key={role} tone="outline">
                  {roles.has(role) ? roles(role) : role}
                </Badge>
              ))}
            </div>
            {review.votes.length ? (
              <div className="grid gap-1">
                <p className="text-muted">{t("votes")}</p>
                <ul className="grid gap-1">
                  {review.votes.map((vote, index) => (
                    <li key={index} className="flex flex-wrap items-center gap-2">
                      <Badge tone="product">
                        {roles.has(String(vote.role)) ? roles(String(vote.role)) : String(vote.role)}
                      </Badge>
                      {decisions.has(String(vote.decision)) ? decisions(String(vote.decision)) : String(vote.decision)}
                      {typeof vote.extend_until === "string" ? <Day value={vote.extend_until} /> : null}
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}
            {review.decision ? <Badge tone="success">{decisions(review.decision)}</Badge> : null}
            {!review.decision && review.extension_until ? (
              <p>
                {t("extendedUntil")} <Day value={review.extension_until} />
              </p>
            ) : null}
            {open ? (
              <ProbationDecision
                key={review.version}
                reviewId={review.id}
                due={review.due_date}
                maxDays={review.allow_extension ? review.max_extension_days : 0}
                proposed={typeof proposed === "string" ? proposed : null}
              />
            ) : null}
          </CardContent>
        </Card>
        {review.decision || review.extension_until ? (
          <Card>
            <CardHeader>
              <CardTitle icon={<FileText aria-hidden />}>{letters("letter")}</CardTitle>
            </CardHeader>
            <CardContent>
              <LetterPanel
                key={review.decision ?? review.extension_until}
                issueLetter={issueProbationLetter.bind(null, review.id)}
                hireId={review.new_hire_id}
                issued={Boolean(review.letter_id)}
                canIssue={hr}
              />
            </CardContent>
          </Card>
        ) : null}
        <Card>
          <CardHeader>
            <CardTitle icon={<CircleHelp aria-hidden />}>{t("guidance")}</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-3 text-sm leading-6 text-muted">
            {Object.entries(guidance).map(([key, value]) => (
              <p key={key}>
                <strong className="text-fg">{decisions.has(key) ? decisions(key) : key}: </strong>
                {locale === "en" ? (value.en ?? value.fa) : value.fa}
              </p>
            ))}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

export default async function ProbationReviewPage({ params }: Props) {
  const { locale, id } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("probation");
  return (
    <>
      <PageHeader
        title={t("form")}
        renderLink={crumbLink}
        breadcrumbs={[{ label: t("title"), href: "/probation" }, { label: t("form") }]}
      />
      <Suspense fallback={<SkeletonCards count={2} />}>
        <Review id={id} />
      </Suspense>
    </>
  );
}
