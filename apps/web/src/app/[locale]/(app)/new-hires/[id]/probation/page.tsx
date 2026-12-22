import { Button } from "@resana/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { SquareArrowOutUpRight } from "lucide-react";
import { getTranslations } from "next-intl/server";
import { Day } from "@/components/day";
import { StatusBadge } from "@/components/status";
import { Link } from "@/i18n/navigation";
import { api } from "@/lib/api/client";
import { load } from "@/lib/data";
import { everyPage } from "@/lib/pages";

type Props = { params: Promise<{ locale: string; id: string }> };

export default async function ProbationTab({ params }: Props) {
  const { id } = await params;
  const t = await getTranslations("hire.probation");
  const decisions = await getTranslations("status.decision");
  const client = await api();
  const all = await everyPage((cursor) =>
    load(client.GET("/v1/probation-reviews", { params: { query: { limit: 100, cursor } } })),
  );
  const reviews = all.filter((review) => review.new_hire_id === id);
  if (reviews.length === 0) return <p className="text-sm text-muted">{t("empty")}</p>;
  return (
    <div className="grid gap-4">
      {reviews.map((review) => (
        <Card key={review.id}>
          <CardHeader className="flex-row flex-wrap items-center justify-between gap-2">
            <CardTitle className="flex items-center gap-2 text-base">
              <StatusBadge kind="probation" value={review.status} />
              {review.decision ? decisions(review.decision) : null}
            </CardTitle>
            <Button asChild variant="outline" size="sm">
              <Link href={`/probation/${review.id}`}>
                <SquareArrowOutUpRight aria-hidden />
                {t("open")}
              </Link>
            </Button>
          </CardHeader>
          <CardContent className="text-sm text-muted">
            {t("due")}: <Day value={review.due_date} />
          </CardContent>
        </Card>
      ))}
    </div>
  );
}
