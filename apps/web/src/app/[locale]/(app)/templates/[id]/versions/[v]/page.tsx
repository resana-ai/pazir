import { Alert } from "@resana/ui/alert";
import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@resana/ui/card";
import { localizeDigits } from "@resana/ui/format";
import { PageHeader } from "@resana/ui/page-header";
import { NativeSelect } from "@resana/ui/select";
import { SkeletonCards } from "@resana/ui/skeleton";
import { GitCompare, Lock } from "lucide-react";
import { notFound } from "next/navigation";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { ActionButton, ReasonButton } from "@/components/action-button";
import { crumbLink } from "@/components/crumbs";
import { Day } from "@/components/day";
import { TemplateStatus } from "@/components/status";
import { TemplateReviewProgress } from "@/components/template-review-progress";
import { VersionDiff } from "@/components/version-diff";
import { approveVersion, requestVersionChanges, submitVersion } from "@/lib/actions";
import { api } from "@/lib/api/client";
import { load, loadIfAllowed } from "@/lib/data";
import { changesOf, clausesOf, comparePair, type VersionOption } from "@/lib/diff";
import { getMe, roles } from "@/lib/session";

type Search = { from?: string; to?: string };
type Props = { params: Promise<{ locale: string; id: string; v: string }>; searchParams: Promise<Search> };

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "templates" });
  return { title: t("diff.title") };
}

/** `/templates/[id]/versions/[v]`: one version's text and review, and a diff of any two versions. */
async function Version({ id, v, searchParams }: { id: string; v: string; searchParams: Promise<Search> }) {
  const t = await getTranslations("templates");
  const statuses = await getTranslations("status.version");
  const nav = await getTranslations("shell");
  const locale = (await getLocale()) as "fa" | "en";
  const client = await api();
  const [template, version, me] = await Promise.all([
    load(client.GET("/v1/contract-templates/{template_id}", { params: { path: { template_id: id } } })),
    load(client.GET("/v1/template-versions/{version_id}", { params: { path: { version_id: v } } })),
    getMe(),
  ]);
  if (version.template_id !== template.id) notFound();
  const role = me ? roles(me) : { hr: false, legal: false };

  const baseIds = [...new Set(template.versions.flatMap((x) => (x.base_version_id ? [x.base_version_id] : [])))];
  const bases = await Promise.all(
    baseIds.map((baseId) =>
      loadIfAllowed(client.GET("/v1/template-versions/{version_id}", { params: { path: { version_id: baseId } } })),
    ),
  );
  const own = [...template.versions].sort((a, b) => b.number - a.number);
  const options: VersionOption[] = [
    ...own.map((x) => ({ id: x.id, number: x.number, title: x.title, status: x.status })),
    ...bases.flatMap((b) => (b ? [{ id: b.id, number: b.number, title: b.title, status: b.status, base: true }] : [])),
  ];
  const label = (option?: VersionOption) =>
    option
      ? `${option.base ? t("baseVersion", { number: localizeDigits(option.number, locale) }) : t("version", { number: localizeDigits(option.number, locale) })} — ${option.title} (${statuses.has(option.status) ? statuses(option.status) : option.status})`
      : "—";

  const pair = comparePair(options, version.id, await searchParams);
  const [diff, before, after] = pair.from
    ? await Promise.all([
        load(
          client.GET("/v1/template-versions/{version_id}/diff", {
            params: { path: { version_id: pair.to }, query: { against: pair.from } },
          }),
        ),
        load(client.GET("/v1/template-versions/{version_id}", { params: { path: { version_id: pair.from } } })),
        pair.to === version.id
          ? Promise.resolve(version)
          : load(client.GET("/v1/template-versions/{version_id}", { params: { path: { version_id: pair.to } } })),
      ])
    : [null, null, null];
  const clauses = clausesOf(version.clauses);
  const dir = template.language === "fa" ? "rtl" : "ltr";
  const editable = !template.base;
  const write = me?.scopes.includes("pazira.templates:write") && !me.is_agent;
  const required = version.approvals_required ?? 1;
  const received = version.approvals_received ?? 0;
  const firstReview = required === 2 && received === 0;

  return (
    <>
      <PageHeader
        title={`${template.name} — ${t("version", { number: localizeDigits(version.number, locale) })}`}
        description={version.title}
        renderLink={crumbLink}
        breadcrumbs={[
          { label: nav("templates"), href: "/templates" },
          { label: template.name, href: `/templates/${template.id}` },
          { label: t("version", { number: localizeDigits(version.number, locale) }) },
        ]}
        meta={
          <>
            <TemplateStatus base={template.base} value={version.status} />
            {template.base ? (
              <span className="text-sm text-muted">{t("notReviewed")}</span>
            ) : version.approved_at ? (
              <span className="text-sm text-muted">
                {t("approvedOn")} <Day value={version.approved_at} />
              </span>
            ) : null}
          </>
        }
        actions={
          editable && write ? (
            <>
              {version.status === "draft" && role.hr ? (
                <ActionButton
                  action={submitVersion.bind(null, version.id, version.version)}
                  label={t("review.submit")}
                  success={t("review.submitted")}
                  variant="product"
                />
              ) : null}
              {version.status === "in_review" && role.legal ? (
                <>
                  <ReasonButton
                    action={requestVersionChanges.bind(null, version.id, version.version)}
                    label={t("review.sendBack")}
                    title={t("review.sendBackTitle")}
                    reasonLabel={t("review.comment")}
                    success={t("review.sentBack")}
                    minLength={3}
                  />
                  {version.can_approve ? (
                    <ActionButton
                      action={approveVersion.bind(null, version.id, version.version)}
                      label={t(firstReview ? "review.record" : "review.approve")}
                      success={t(firstReview ? "review.recorded" : "review.approved")}
                      variant="product"
                    />
                  ) : null}
                </>
              ) : null}
            </>
          ) : null
        }
      />
      <div className="grid gap-6">
        {editable && required === 2 ? (
          <TemplateReviewProgress
            received={received}
            mine={version.approved_by_me === true}
            pending={version.status === "in_review"}
          />
        ) : null}
        <Card>
          <CardHeader>
            <CardTitle icon={<GitCompare aria-hidden />}>{t("diff.compare")}</CardTitle>
            <CardDescription>{t("diff.compareHint")}</CardDescription>
          </CardHeader>
          <CardContent className="grid gap-5">
            <form className="flex flex-wrap items-end gap-3" aria-label={t("diff.compare")}>
              <label className="flex min-w-56 flex-1 flex-col gap-1.5 text-sm font-medium">
                {t("diff.from")}
                <NativeSelect name="from" defaultValue={pair.from ?? ""}>
                  {options.map((option) => (
                    <option key={option.id} value={option.id}>
                      {label(option)}
                    </option>
                  ))}
                </NativeSelect>
              </label>
              <label className="flex min-w-56 flex-1 flex-col gap-1.5 text-sm font-medium">
                {t("diff.to")}
                <NativeSelect name="to" defaultValue={pair.to}>
                  {options.map((option) => (
                    <option key={option.id} value={option.id}>
                      {label(option)}
                    </option>
                  ))}
                </NativeSelect>
              </label>
              <Button type="submit" variant="outline">
                <GitCompare aria-hidden /> {t("diff.show")}
              </Button>
            </form>
            {diff && before && after ? (
              <section aria-labelledby="diff-heading" className="grid gap-4">
                <h2 id="diff-heading" className="text-base font-bold">
                  <GitCompare aria-hidden className="me-2 inline-block size-4 shrink-0 align-[-0.15em] text-muted" />
                  {t("diff.heading", {
                    to: label(options.find((o) => o.id === pair.to)),
                    from: label(options.find((o) => o.id === pair.from)),
                  })}
                </h2>
                <VersionDiff
                  changes={changesOf(diff.clauses)}
                  before={clausesOf(before.clauses)}
                  after={clausesOf(after.clauses)}
                  language={template.language}
                  variables={diff.variables}
                  rules={diff.rules}
                />
              </section>
            ) : (
              <Alert tone="info">{t("diff.nothing")}</Alert>
            )}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>
              {t("clauses")} — {version.title}
            </CardTitle>
          </CardHeader>
          <CardContent>
            <ol dir={dir} lang={template.language} className="grid list-inside list-decimal gap-3 text-sm leading-7">
              {clauses.map((clause) => (
                <li key={clause.id}>
                  <strong>{clause.title}</strong>{" "}
                  {clause.locked ? (
                    <Badge tone="outline" className="align-middle">
                      <Lock aria-hidden /> {t("locked")}
                    </Badge>
                  ) : null}{" "}
                  <span className="text-muted">{clause.body}</span>
                </li>
              ))}
            </ol>
          </CardContent>
        </Card>
      </div>
    </>
  );
}

export default async function TemplateVersionPage({ params, searchParams }: Props) {
  const { locale, id, v } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("templates");
  return (
    <Suspense fallback={<SkeletonCards count={2} label={t("loading")} />}>
      <Version id={id} v={v} searchParams={searchParams} />
    </Suspense>
  );
}
