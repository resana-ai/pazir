import { Button } from "@resana/ui/button";
import { ArrowLeft, ArrowRight, Search, X } from "lucide-react";
import { getLocale, getTranslations } from "next-intl/server";
import type { ReactNode } from "react";
import { Link } from "@/i18n/navigation";

export type QueueParams = Record<string, string | string[] | undefined>;
type Kind = "drafts" | "signatures";
const sources = ["kadr", "fori", "niroo", "mcp", "csv", "manual"] as const;
const pageSize = 20;
const field = "min-h-11 rounded-control border border-line bg-surface px-3 py-2 text-sm text-fg";

export function reviewParams(params: QueueParams, kind: Kind) {
  const value = (key: string) => (typeof params[key] === "string" ? params[key].trim() : "");
  const q = value("q").slice(0, 100);
  const page = /^[1-9]\d{0,5}$/.test(value("page")) ? Math.min(500001, Number(value("page"))) : 1;
  const source = kind === "drafts" ? sources.find((s) => s === value("source")) : undefined;
  const focus = kind === "drafts" ? value("focus").slice(0, 40) : "";
  const order = kind === "signatures" ? ["employee", "employer"].find((s) => s === value("first")) : undefined;
  return { kind, q, page, source, focus, order, offset: (page - 1) * pageSize, limit: pageSize };
}

type Props = {
  filters: ReturnType<typeof reviewParams>;
  count: number;
  children: ReactNode;
};

export async function ReviewQueue({ filters, count, children }: Props) {
  const { kind, q, page, source, focus, order, offset, limit } = filters;
  const drafts = kind === "drafts";
  const fa = (await getLocale()) === "fa";
  const sourceLabel = await getTranslations("status.source");
  const t = await getTranslations("reviewQueue");
  const pathname = drafts ? "/drafts" : "/signatures";
  const fmt = new Intl.NumberFormat(fa ? "fa-IR" : "en");
  const last = Math.max(1, Math.ceil(count / limit));
  const href = (number: number) => ({
    pathname,
    query: {
      ...(q && { q }),
      ...(source && { source }),
      ...(order && { first: order }),
      ...(focus && { focus }),
      ...(number > 1 && { page: number }),
    },
  });
  const hasFilters = Boolean(q || source || order || focus);
  return (
    <section className="grid min-w-0 gap-5" data-review-queue={kind}>
      {focus ? (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-control border border-line px-4 py-2">
          <p className="text-sm">{count ? t("focused") : t("noLongerPending")}</p>
          <Button asChild variant="outline">
            <Link href={pathname}>{t("showAll")}</Link>
          </Button>
        </div>
      ) : (
        <form
          method="get"
          role="search"
          key={JSON.stringify([q, source, order])}
          className="flex flex-wrap items-center gap-2"
        >
          <input
            type="search"
            name="q"
            dir="auto"
            maxLength={100}
            defaultValue={q}
            aria-label={t("searchLabel")}
            placeholder={t("searchLabel")}
            className={field + " min-w-0 grow basis-64"}
          />
          {drafts ? (
            <select name="source" className={field} defaultValue={source ?? ""} aria-label={t("source")}>
              <option value="">{t("allSources")}</option>
              {sources.map((k) => (
                <option key={k} value={k}>
                  {sourceLabel(k)}
                </option>
              ))}
            </select>
          ) : (
            <select name="first" className={field} defaultValue={order ?? ""} aria-label={t("first")}>
              <option value="">{t("allOrders")}</option>
              <option value="employee">{t("employeeFirst")}</option>
              <option value="employer">{t("employerFirst")}</option>
            </select>
          )}
          <Button type="submit" className="min-h-11">
            <Search aria-hidden />
            {t("apply")}
          </Button>
          {hasFilters && (
            <Button asChild variant="ghost" className="min-h-11">
              <Link href={pathname}>
                <X aria-hidden />
                {t("clear")}
              </Link>
            </Button>
          )}
        </form>
      )}
      {count && offset < count ? (
        <p className="text-sm tabular-nums text-muted" role="status">
          {t("range", {
            start: fmt.format(offset + 1),
            end: fmt.format(Math.min(offset + limit, count)),
            count: fmt.format(count),
          })}
        </p>
      ) : null}
      {offset >= count && page > 1 ? (
        <div className="grid justify-items-start gap-3 rounded-control border border-line p-5">
          <p role="status">{t("changed")}</p>
          <Button asChild variant="outline">
            <Link href={href(last)}>{t("goBack")}</Link>
          </Button>
        </div>
      ) : count === 0 && hasFilters ? (
        !focus && (
          <p className="rounded-control border border-line p-5 text-sm" role="status">
            {t("noMatches")}
          </p>
        )
      ) : (
        children
      )}
      {last > 1 && page <= last && (
        <nav
          aria-label={t("pages")}
          className="flex flex-wrap items-center justify-between gap-3 border-t border-line pt-4"
        >
          {page > 1 ? (
            <Button asChild variant="outline" className="min-h-11">
              <Link rel="prev" href={href(page - 1)}>
                <ArrowLeft className="rtl:rotate-180" aria-hidden />
                {t("previous")}
              </Link>
            </Button>
          ) : (
            <span />
          )}
          <span className="text-sm tabular-nums text-muted">
            {t("page", { page: fmt.format(page), total: fmt.format(last) })}
          </span>
          {page < last ? (
            <Button asChild variant="outline" className="min-h-11">
              <Link rel="next" href={href(page + 1)}>
                {t("next")}
                <ArrowRight className="rtl:rotate-180" aria-hidden />
              </Link>
            </Button>
          ) : (
            <span />
          )}
        </nav>
      )}
    </section>
  );
}
