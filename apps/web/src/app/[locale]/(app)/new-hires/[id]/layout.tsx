import { Button } from "@resana/ui/button";
import { PageHeader } from "@resana/ui/page-header";
import { SkeletonCards } from "@resana/ui/skeleton";
import { FolderDown, Send } from "lucide-react";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { type ReactNode, Suspense } from "react";
import { ActionButton, ReasonButton } from "@/components/action-button";
import { crumbLink } from "@/components/crumbs";
import { Day } from "@/components/day";
import { StatusBadge } from "@/components/status";
import { TabNav } from "@/components/tab-nav";
import { inviteHire, withdrawHire } from "@/lib/actions";
import { api } from "@/lib/api/client";
import { load } from "@/lib/data";
import { getMe, roles } from "@/lib/session";

type Props = { children: ReactNode; params: Promise<{ locale: string; id: string }> };

const CLOSED = new Set(["withdrawn", "left", "confirmed", "not_confirmed"]);
const REASONS = ["offer_declined", "contract_declined", "no_show", "candidate_withdrew", "employer_cancelled"] as const;

async function Header({ id }: { id: string }) {
  const t = await getTranslations("hire");
  const nav = await getTranslations("shell");
  const reasons = await getTranslations("status.withdraw");
  const [hire, me] = await Promise.all([
    load((await api()).GET("/v1/new-hires/{new_hire_id}", { params: { path: { new_hire_id: id } } })),
    getMe(),
  ]);
  const full = "readiness" in hire ? hire : null;
  const hr = me ? roles(me).hr : false;
  const base = `/new-hires/${id}`;
  const tabs = [
    { href: base, label: t("tabs.overview") },
    { href: `${base}/contract`, label: t("tabs.contract") },
    { href: `${base}/documents`, label: t("tabs.documents") },
    { href: `${base}/tasks`, label: t("tabs.tasks") },
    { href: `${base}/equipment`, label: t("tabs.equipment") },
    { href: `${base}/check-ins`, label: t("tabs.checkins") },
    { href: `${base}/probation`, label: t("tabs.probation") },
  ];
  return (
    <>
      <PageHeader
        title={hire.name_fa}
        description={hire.position_title}
        renderLink={crumbLink}
        breadcrumbs={[{ label: nav("newHires"), href: "/new-hires" }, { label: hire.name_fa }]}
        meta={
          full ? (
            <div className="flex flex-wrap items-center gap-2 text-sm text-muted">
              <StatusBadge kind="newHire" value={full.status} />
              {CLOSED.has(full.status) ? null : <StatusBadge kind="readiness" value={full.readiness} />}
              <span>
                {t("startDate")}: <Day value={full.start_date} />
              </span>
            </div>
          ) : null
        }
        actions={
          full ? (
            <div className="flex flex-wrap gap-2">
              {/* the personnel file is a download through a route handler, not a page */}
              {hr ? (
                <Button asChild variant="ghost" size="sm">
                  <a href={`/api/new-hires/${id}/export`} download>
                    <FolderDown aria-hidden /> {t("actions.personnelFile")}
                  </a>
                </Button>
              ) : null}
              {CLOSED.has(full.status) ? null : (
                <>
                  {["draft", "invited"].includes(full.status) && !full.claimed_at ? (
                    <ActionButton
                      action={inviteHire.bind(null, id)}
                      label={t("actions.invite")}
                      success={t("actions.invited")}
                      icon={<Send aria-hidden />}
                      variant="product"
                    />
                  ) : null}
                  <ReasonButton
                    action={withdrawHire.bind(null, id)}
                    label={t("actions.withdraw")}
                    title={t("actions.withdrawTitle")}
                    description={t("actions.withdrawBody")}
                    success={t("actions.withdrawn")}
                    reasonLabel={t("actions.withdrawReason")}
                    choices={REASONS.map((value) => ({ value, label: reasons(value) }))}
                    tone="danger"
                    variant="danger-ghost"
                  />
                </>
              )}
            </div>
          ) : null
        }
      />
      <TabNav label={t("tabs.label")} tabs={tabs} />
    </>
  );
}

export default async function HireLayout({ children, params }: Props) {
  const { locale, id } = await params;
  setRequestLocale(locale);
  return (
    <>
      <Suspense fallback={<SkeletonCards count={1} />}>
        <Header id={id} />
      </Suspense>
      <Suspense fallback={<SkeletonCards count={2} />}>{children}</Suspense>
    </>
  );
}
