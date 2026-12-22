import { Search } from "lucide-react";
import { Button } from "@resana/ui/button";
import { Card, CardContent } from "@resana/ui/card";
import { PageHeader } from "@resana/ui/page-header";
import { SkeletonTable } from "@resana/ui/skeleton";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { Day } from "@/components/day";
import { StatusBadge } from "@/components/status";
import { Link } from "@/i18n/navigation";
import { api } from "@/lib/api/client";
import { load } from "@/lib/data";

type Query = Record<string, string | string[] | undefined>;
type Props = { params: Promise<{ locale: string }>; searchParams: Promise<Query> };
const states = ["open", "scheduled", "awaiting_decision", "decided"];
const size = 20;

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "probation" });
  return { title: t("title") };
}

async function Reviews({ search }: { search: Promise<Query> }) {
  const params = await search;
  const value = (key: string) => (typeof params[key] === "string" ? params[key].trim() : "");
  const q = value("q").slice(0, 120);
  const status = states.find((s) => s === value("status"));
  const days = ["0", "7", "30"].find((n) => n === value("days"));
  const page = /^[1-9]\d{0,6}$/.test(value("page")) ? Number(value("page")) : 1;
  const offset = (page - 1) * size;
  const t = await getTranslations("probation");
  const hire = await getTranslations("hire.probation");
  const label = await getTranslations("status.probation");
  const locale = await getLocale();
  const fa = locale === "fa";
  const result = await load(
    (await api()).GET("/v1/probation-reviews", {
      params: {
        query: {
          q: q || undefined,
          status: status ? [status] : undefined,
          due_within_days: days ? Number(days) : undefined,
          offset,
          limit: size,
        },
      },
    }),
  );
  const total = result.total ?? result.items.length;
  const href = (number: number) =>
    ({
      pathname: "/probation",
      query: {
        ...(q ? { q } : {}),
        ...(status ? { status } : {}),
        ...(days ? { days } : {}),
        ...(number > 1 ? { page: String(number) } : {}),
      },
    }) as const;
  const field = "min-h-10 rounded-md border border-line bg-surface px-3 text-sm";
  const fmt = new Intl.NumberFormat(locale);
  return (
    <div className="grid gap-4">
      <form
        key={JSON.stringify([q, status, days])}
        method="get"
        role="search"
        className="flex flex-wrap items-center gap-2"
      >
        <input
          type="search"
          name="q"
          maxLength={120}
          defaultValue={q}
          dir="auto"
          aria-label={fa ? "جست‌وجوی همکار" : "Search hires"}
          placeholder={fa ? "نام یا عنوان شغلی" : "Name or position"}
          className={field + " min-w-0 grow"}
        />
        <select name="status" defaultValue={status ?? ""} aria-label={t("decision")} className={field}>
          <option value="">{fa ? "همهٔ وضعیت‌ها" : "All statuses"}</option>
          {states.map((s) => (
            <option key={s} value={s}>
              {label(s as "open")}
            </option>
          ))}
        </select>
        <select name="days" defaultValue={days ?? ""} aria-label={hire("due")} className={field}>
          <option value="">{fa ? "همهٔ مهلت‌ها" : "All due dates"}</option>
          <option value="0">{fa ? "تا امروز" : "Due by today"}</option>
          <option value="7">{fa ? "تا ۷ روز دیگر" : "Due within 7 days"}</option>
          <option value="30">{fa ? "تا ۳۰ روز دیگر" : "Due within 30 days"}</option>
        </select>
        <Button type="submit">
          <Search aria-hidden />
          {fa ? "جست‌وجو" : "Search"}
        </Button>
        <Button asChild variant="outline">
          <Link href="/probation">{fa ? "پاک کردن" : "Clear"}</Link>
        </Button>
      </form>
      <Card>
        <CardContent className="pt-4">
          {result.items.length ? (
            <Table>
              <THead>
                <TR>
                  <TH>{t("title")}</TH>
                  <TH>{hire("due")}</TH>
                  <TH>{t("decision")}</TH>
                </TR>
              </THead>
              <TBody>
                {result.items.map((review) => (
                  <TR key={review.id}>
                    <TD>
                      <Link href={`/probation/${review.id}`} className="font-medium text-accent hover:underline">
                        {review.hire_name ?? review.new_hire_id}
                      </Link>
                    </TD>
                    <TD>
                      <Day value={review.due_date} />
                    </TD>
                    <TD>
                      <StatusBadge kind="probation" value={review.status} />
                    </TD>
                  </TR>
                ))}
              </TBody>
            </Table>
          ) : (
            <p role="status" className="py-6 text-center text-muted">
              {q || status || days || page > 1 ? (fa ? "نتیجه‌ای پیدا نشد." : "No reviews found.") : t("empty")}
            </p>
          )}
        </CardContent>
      </Card>
      <nav aria-label={t("title")} className="flex flex-wrap items-center gap-2">
        <span className="me-auto text-sm text-muted">
          {result.items.length ? (
            <bdi>
              {fmt.format(offset + 1)}–{fmt.format(offset + result.items.length)}
            </bdi>
          ) : (
            fmt.format(0)
          )}
          {fa ? " از " : " of "}
          {fmt.format(total)}
        </span>
        {page > 1 && (
          <Button asChild variant="outline">
            <Link href={href(1)}>{fa ? "اول" : "First"}</Link>
          </Button>
        )}
        {page > 1 && (
          <Button asChild variant="outline">
            <Link rel="prev" href={href(page - 1)}>
              {fa ? "قبلی" : "Previous"}
            </Link>
          </Button>
        )}
        {offset + size < total && (
          <Button asChild variant="outline">
            <Link rel="next" href={href(page + 1)}>
              {fa ? "بعدی" : "Next"}
            </Link>
          </Button>
        )}
      </nav>
    </div>
  );
}

export default async function ProbationPage({ params, searchParams }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("probation");
  return (
    <>
      <PageHeader title={t("title")} description={t("description")} />
      <Suspense fallback={<SkeletonTable rows={4} />}>
        <Reviews search={searchParams} />
      </Suspense>
    </>
  );
}
