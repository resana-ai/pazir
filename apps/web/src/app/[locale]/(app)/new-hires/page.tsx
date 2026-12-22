import { PinnedViews } from "./pinned-views";
import type { components } from "@/lib/api/schema";
import { BoardFilters } from "./board-filters";
import { workflowsUrl } from "@/lib/copilot";
import { getMe, roles } from "@/lib/session";
import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { EmptyState } from "@resana/ui/empty-state";
import { formatDate } from "@resana/ui/format";
import { Input } from "@resana/ui/input";
import { Kanban, type KanbanColumn } from "@resana/ui/kanban";
import { CollectionIntro, CollectionReview } from "@/components/product-scene";
import { PageHeader } from "@resana/ui/page-header";
import { NativeSelect } from "@resana/ui/select";
import { SkeletonCards } from "@resana/ui/skeleton";
import { FileUp, Plus, Search, Send, SlidersHorizontal, X } from "lucide-react";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { StatusBadge, toneOf } from "@/components/status";
import { Link } from "@/i18n/navigation";
import { api } from "@/lib/api/client";
import { BRAND_ID } from "@/lib/constants";
import { load } from "@/lib/data";

type Search = Partial<
  Record<"q" | "readiness" | "stage" | "department" | "location" | "start_from" | "start_to" | "cursor", string>
>;
type Props = { params: Promise<{ locale: string }>; searchParams: Promise<Search> };

const COLUMNS = [
  "draft",
  "invited",
  "offer_accepted",
  "contract_signed",
  "preboarding",
  "onboarding",
  "probation",
] as const;

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "newHires" });
  return { title: t("title") };
}

function criteria(params: Search): Search {
  const values: Search = {};
  for (const key of [
    "q",
    "readiness",
    "stage",
    "department",
    "location",
    "start_from",
    "start_to",
    "cursor",
  ] as const) {
    const value = params[key];
    if (typeof value !== "string" || !value.trim()) continue;
    if (key === "stage" && !COLUMNS.some((stage) => stage === value)) continue;
    if (key === "readiness" && !["ready", "at_risk", "blocked"].includes(value)) continue;
    if (key === "start_from" || key === "start_to") {
      const date = new Date(value);
      if (
        !Number.isFinite(date.getTime()) ||
        date.toISOString().slice(0, 10) !== value ||
        value < "1900-01-01" ||
        value > "2100-12-31"
      )
        continue;
    }
    values[key] = key === "cursor" ? value : value.trim().slice(0, 100);
  }
  return values;
}

function boardUrl(filters: Search, remove?: string, cursor?: string) {
  const params = new URLSearchParams(filters);
  params.delete("cursor");
  if (remove) params.delete(remove);
  if (cursor) params.set("cursor", cursor);
  return { pathname: "/new-hires", query: Object.fromEntries(params) } as const;
}

async function Board({ filters, hr }: { filters: Search; hr: boolean }) {
  const { stage, ...other } = filters;
  const visible = COLUMNS.filter((name) => !stage || stage === name);
  const t = await getTranslations("newHires");
  const statuses = await getTranslations("status.newHire");
  const locale = (await getLocale()) as "fa" | "en";
  const fa = locale === "fa";
  if (filters.start_from && filters.start_to && filters.start_to < filters.start_from) {
    return (
      <p role="alert">
        {fa ? "تاریخ پایان نباید پیش از تاریخ آغاز باشد." : "The end date cannot be earlier than the start date."}
      </p>
    );
  }
  const page = await load(
    (await api()).GET("/v1/new-hires", {
      params: {
        query: {
          limit: 100,
          ...other,
          status: visible,
        },
      },
    }),
  );
  if (!page.items.length && Object.keys(filters).length) {
    return (
      <p role="status">
        {fa ? "نیرویی با این فیلترها پیدا نشد." : "No matching hires."}{" "}
        <Link className="underline" href="/new-hires">
          {fa ? "حذف فیلترها" : "Reset filters"}
        </Link>
      </p>
    );
  }
  if (!page.items.length) {
    return (
      <Card>
        <EmptyState
          art="people"
          product={BRAND_ID}
          locale={locale}
          title={t("emptyTitle")}
          description={t("emptyBody")}
          actions={
            hr ? (
              <Button asChild>
                <Link href="/new-hires/new">
                  <Plus aria-hidden /> {t("add")}
                </Link>
              </Button>
            ) : undefined
          }
        />
      </Card>
    );
  }
  const columns: KanbanColumn[] = visible.map((status) => ({
    id: status,
    title: statuses(status),
    tone: toneOf("newHire", status),
    locked: true,
    cards: page.items
      .filter((hire) => hire.status === status)
      .sort((a, b) => a.start_date.localeCompare(b.start_date))
      .map((hire) => ({
        id: hire.id,
        label: hire.name_fa,
        content: (
          <div className="flex flex-col gap-1.5">
            <Link
              href={
                hr && hire.needs_review ? { pathname: "/drafts", query: { focus: hire.id } } : `/new-hires/${hire.id}`
              }
              className="font-semibold text-fg hover:text-accent"
            >
              {hire.name_fa}
            </Link>
            <span className="text-xs text-muted [overflow-wrap:anywhere]">{hire.position_title}</span>
            {status === "draft" && (
              <span className="text-xs font-medium">
                {hire.needs_review
                  ? fa
                    ? "منتظر تأیید منابع انسانی"
                    : "Awaiting HR review"
                  : fa
                    ? "هنوز دعوت نشده"
                    : "Not invited yet"}
              </span>
            )}
            <div className="flex flex-wrap items-center gap-1.5">
              <StatusBadge kind="readiness" value={hire.readiness} />
              <Badge tone="outline">{t("start", { date: formatDate(hire.start_date, locale) })}</Badge>
            </div>
          </div>
        ),
      })),
  }));
  return (
    <section aria-label={t("board")}>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3 text-sm">
        <span role="status">
          {(page.total ?? page.items.length).toLocaleString(fa ? "fa-IR" : "en")}{" "}
          {fa ? "نفر" : (page.total ?? page.items.length) === 1 ? "hire" : "hires"}
          {(page.total ?? 0) > page.items.length
            ? fa
              ? ` · ${page.items.length.toLocaleString("fa-IR")} نفر در این صفحه`
              : ` · ${page.items.length} on this page`
            : ""}
        </span>
        {filters.cursor && (
          <Link href={boardUrl(filters)} className="underline">
            {fa ? "صفحهٔ اول" : "First page"}
          </Link>
        )}
        {page.next_cursor && (
          <Link href={boardUrl(filters, undefined, page.next_cursor)} className="underline">
            {fa ? "صفحهٔ بعد" : "Next page"}
          </Link>
        )}
      </div>
      <Kanban columns={columns} emptyText={t("empty")} />
    </section>
  );
}

export default function NewHiresPage(props: Props) {
  return (
    <Suspense fallback={<SkeletonCards count={3} />}>
      <FilteredBoard {...props} />
    </Suspense>
  );
}

async function FilteredBoard({ params, searchParams }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("newHires");
  const readiness = await getTranslations("status.readiness");
  const common = await getTranslations("common");
  const stages = await getTranslations("status.newHire");
  const filters = criteria(await searchParams);
  const endpoint = workflowsUrl();
  const me = await getMe();
  const hr = Boolean(me && roles(me).hr);
  const coreOrg = me?.org_id && me.orgs.some(({ id }) => id === me.org_id) && hr ? me.org_id : null;
  const fa = locale === "fa";
  const extra = {
    department: fa ? "نام دقیق واحد" : "Exact department",
    location: fa ? "محل کار دقیق" : "Exact location",
    start_from: fa ? "شروع کار از" : "Start from",
    start_to: fa ? "شروع کار تا" : "Start through",
  };
  const { data: pins } = await (await api()).GET("/v1/saved-hire-views");
  const active = Object.entries(filters).filter(([key]) => key !== "cursor");
  return (
    <>
      <CollectionIntro>
        <PageHeader
          className="collection-title"
          title={t("title")}
          description={t("description")}
          actions={
            <>
              <CollectionReview endpoint={endpoint} org={coreOrg} locale={locale} />
              {hr && (
                <>
                  <Button asChild variant="outline">
                    <Link href="/bulk">
                      <Send aria-hidden /> {t("bulk")}
                    </Link>
                  </Button>
                  <Button asChild variant="outline">
                    <Link href="/new-hires/import">
                      <FileUp aria-hidden /> {t("import")}
                    </Link>
                  </Button>
                  <Button asChild>
                    <Link href="/new-hires/new">
                      <Plus aria-hidden /> {t("add")}
                    </Link>
                  </Button>
                </>
              )}
            </>
          }
        />
      </CollectionIntro>
      <BoardFilters selection={JSON.stringify(filters)}>
        <label className="flex min-w-60 flex-1 flex-col gap-1.5 text-sm font-medium">
          {t("searchLabel")}
          <Input name="q" type="search" defaultValue={filters.q} maxLength={100} />
        </label>
        <label className="flex flex-col gap-1.5 text-sm font-medium">
          {t("readinessFilter")}
          <NativeSelect name="readiness" defaultValue={filters.readiness ?? ""}>
            <option value="">{common("all")}</option>
            {(["ready", "at_risk", "blocked"] as const).map((value) => (
              <option key={value} value={value}>
                {readiness(value)}
              </option>
            ))}
          </NativeSelect>
        </label>
        <label className="flex flex-col gap-1.5 text-sm font-medium">
          {fa ? "مرحله" : "Stage"}
          <NativeSelect name="stage" defaultValue={filters.stage ?? ""}>
            <option value="">{common("all")}</option>
            {COLUMNS.map((value) => (
              <option key={value} value={value}>
                {stages(value)}
              </option>
            ))}
          </NativeSelect>
        </label>
        <Button type="submit" variant="outline">
          <Search aria-hidden /> {common("filter")}
        </Button>
        <details className="w-full" open={Object.keys(extra).some((key) => filters[key as keyof Search])}>
          <summary className="flex cursor-pointer items-center gap-2 text-sm font-semibold">
            <SlidersHorizontal size={16} aria-hidden />
            {fa ? "فیلترهای پیشرفته" : "Advanced filters"}
          </summary>
          <div className="daily-criteria">
            {Object.entries(extra).map(([key, label]) => (
              <label key={key}>
                {label}
                <Input
                  name={key}
                  type={key.startsWith("start_") ? "date" : "text"}
                  min="1900-01-01"
                  max="2100-12-31"
                  maxLength={100}
                  defaultValue={filters[key as keyof Search]}
                />
              </label>
            ))}
          </div>
        </details>
        {active.length > 0 && (
          <div className="daily-chips w-full text-sm">
            {active.map(([key, value]) => {
              const description =
                key === "stage"
                  ? stages(value)
                  : key === "readiness"
                    ? readiness(value)
                    : key === "q"
                      ? value
                      : extra[key as keyof typeof extra] + " · " + value;
              return (
                <Link
                  href={boardUrl(filters, key)}
                  key={key}
                  className="inline-flex max-w-full items-center gap-2 rounded-lg border border-line px-3 py-1.5"
                  aria-label={(fa ? "حذف " : "Remove ") + description}
                >
                  <bdi>{description}</bdi>
                  <X size={14} aria-hidden />
                </Link>
              );
            })}
            <Link href="/new-hires" className="ms-auto underline">
              {fa ? "حذف همهٔ فیلترها" : "Reset filters"}
            </Link>
          </div>
        )}
      </BoardFilters>
      <PinnedViews fa={fa} pins={pins} filters={Object.fromEntries(active) as components["schemas"]["HireFilters"]} />
      <Suspense key={JSON.stringify(filters)} fallback={<SkeletonCards count={3} label={t("loading")} />}>
        <Board filters={filters} hr={hr} />
      </Suspense>
    </>
  );
}
