import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { PageHeader } from "@resana/ui/page-header";
import { SkeletonCards } from "@resana/ui/skeleton";
import { CalendarClock, Table2 } from "lucide-react";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { crumbLink } from "@/components/crumbs";
import { Day } from "@/components/day";
import { InviteImported } from "@/components/import-actions";
import { ImportReport } from "@/components/import-report";
import { Link } from "@/i18n/navigation";
import { inviteHires } from "@/lib/actions";
import { api } from "@/lib/api/client";
import { load } from "@/lib/data";
import { createdHires } from "@/lib/import";

type Props = { params: Promise<{ locale: string; id: string }> };

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "import" });
  return { title: t("resultTitle") };
}

async function Result({ id }: { id: string }) {
  const t = await getTranslations("import");
  const job = await load(
    (await api()).GET("/v1/new-hires/import/{import_id}", { params: { path: { import_id: id } } }),
  );
  const people = createdHires(job);
  return (
    <div className="grid gap-6">
      <p className="text-sm text-muted">
        <span className="font-medium text-fg" dir="auto">
          {job.filename}
        </span>{" "}
        · <Day value={job.created_at} withTime />
      </p>
      {job.dry_run ? (
        <Alert
          tone="info"
          title={t("dryRunNote")}
          action={
            <Button asChild size="sm" variant="outline">
              <Link href="/new-hires/import">
                <CalendarClock aria-hidden />
                {t("another")}
              </Link>
            </Button>
          }
        />
      ) : (
        <Alert tone="success" title={t("created", { count: people.length })}>
          {t("draftsNote")}
        </Alert>
      )}
      <ImportReport job={job} />
      {people.length ? (
        <Card>
          <CardHeader className="flex-row flex-wrap items-center justify-between gap-3">
            <CardTitle icon={<Table2 aria-hidden />}>{t("createdList")}</CardTitle>
            <InviteImported
              invite={inviteHires.bind(
                null,
                people.map((person) => person.id),
              )}
              count={people.length}
            />
          </CardHeader>
          <CardContent className="pt-0">
            <ul className="grid gap-2 sm:grid-cols-2">
              {people.map((person) => (
                <li key={person.id}>
                  <Link
                    href={`/new-hires/${person.id}`}
                    className="flex min-h-11 items-center rounded-control border border-line px-3 font-medium text-accent hover:bg-surface-2"
                  >
                    {person.name}
                  </Link>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}

export default async function ImportResultPage({ params }: Props) {
  const { locale, id } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("import");
  const nav = await getTranslations("shell");
  return (
    <>
      <PageHeader
        title={t("resultTitle")}
        renderLink={crumbLink}
        breadcrumbs={[
          { label: nav("newHires"), href: "/new-hires" },
          { label: t("title"), href: "/new-hires/import" },
          { label: t("resultTitle") },
        ]}
      />
      <Suspense fallback={<SkeletonCards count={3} label={t("loading")} />}>
        <Result id={id} />
      </Suspense>
    </>
  );
}
