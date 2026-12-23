"use client";

import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { DatePicker } from "@resana/ui/date-picker";
import { CalendarClock } from "lucide-react";
import { useLocale } from "next-intl";
import { useState, useTransition } from "react";
import { useRouter } from "@/i18n/navigation";
import { reviseStart } from "@/lib/actions";
import type { components } from "@/lib/api/schema";
import { Day } from "./day";

type Review = components["schemas"]["StartReview"];

export function StartReview({ id, current }: { id: string; current: string }) {
  const fa = useLocale() === "fa";
  const router = useRouter();
  const [busy, begin] = useTransition();
  const [day, setDay] = useState(current);
  const [review, setReview] = useState<Review>();
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);

  function change(next: string | null) {
    setDay(next ?? current);
    setReview(undefined);
    setError("");
    setSaved(false);
  }

  function request(confirm?: Review) {
    begin(async () => {
      setError("");
      setSaved(false);
      try {
        const result = await reviseStart(
          id,
          day,
          confirm ? { version: confirm.version, digest: confirm.preview_sha256 } : undefined,
        );
        if (!result.ok || !result.data) {
          setReview(undefined);
          setError(result.message || (fa ? "تاریخ را بررسی کنید." : "Check the date."));
          return;
        }
        const next = result.data as Review;
        setReview(next.applied ? undefined : next);
        if (next.applied) {
          setSaved(true);
          router.refresh();
        }
      } catch {
        setReview(undefined);
        setError(fa ? "اتصال برقرار نشد. صفحه را به‌روز کنید." : "Connection lost. Refresh before retrying.");
      }
    });
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>
          <CalendarClock aria-hidden className="me-2 inline-block size-4 align-[-0.15em] text-muted" />
          {fa ? "تغییر روز اول" : "Move the first day"}
        </CardTitle>
      </CardHeader>
      <CardContent className="grid gap-3 text-sm">
        <p>
          {fa ? "شروع فعلی" : "Current start"} · <Day value={current} />
        </p>
        <label htmlFor="revised-first-day" className="font-medium">
          {fa ? "تاریخ پیشنهادی" : "Proposed first day"}
        </label>
        <div className="flex flex-wrap items-center gap-2">
          <DatePicker id="revised-first-day" clearable={false} value={day} disabled={busy} onChange={change} />
          <Button
            type="button"
            variant="outline"
            disabled={busy}
            onClick={() => change(new Date(Date.parse(current) + 7 * 86400000).toISOString().slice(0, 10))}
          >
            {fa ? "یک هفته بعد" : "Postpone seven days"}
          </Button>
        </div>
        {!review && (
          <Button
            type="button"
            className="justify-self-start"
            disabled={day === current}
            loading={busy}
            onClick={() => request()}
          >
            {fa ? "بررسی هفتهٔ اول" : "Review first week"}
          </Button>
        )}
        {error && (
          <Alert tone="danger">
            {error} {fa ? "پیش از تأیید دوباره بررسی کنید." : "Review again before confirming."}
          </Alert>
        )}
        {saved && <Alert tone="success">{fa ? "تاریخ پورتال به‌روز شد." : "Portal date updated."}</Alert>}
        {review && (
          <section aria-live="polite" className="grid gap-3 break-words">
            <h3 className="font-semibold">
              {fa ? "مهلت‌های جابه‌جا شده" : "Relative deadlines"} · {review.moving.length}
            </h3>
            {review.moving.map((row) => (
              <p key={row.id}>
                {fa ? row.title : row.title_en} · <Day value={row.due_date} /> {fa ? "تا" : "to"}{" "}
                <Day value={row.revised} />
              </p>
            ))}
            <p className="text-muted">
              {fa ? "یادآوری‌های جابه‌جا شده" : "Rescheduled reminders"} · {review.reminders_moved}
            </p>
            <h3 className="border-t pt-3 font-semibold">
              {fa ? "مهلت‌های ثابت" : "Fixed deadlines"} · {review.fixed_tasks.length}
            </h3>
            {review.fixed_tasks.map((row) => (
              <p key={row.id}>
                {fa ? row.title : row.title_en} · <Day value={row.due_date} />
              </p>
            ))}
            <p className="text-muted">
              {fa ? "کارهای انجام‌شده بدون تغییر" : "Completed tasks unchanged"} · {review.completed_count}
            </p>
            <h3 className="border-t pt-3 font-semibold">
              {fa ? "قرارهای ثابت" : "Fixed appointments"} · {review.appointments.length}
            </h3>
            {review.appointments.map((item) => (
              <Alert key={item.id} tone={item.conflict ? "warning" : "info"}>
                {item.title} · <Day value={item.starts_at} withTime />
                {item.conflict && (
                  <p>
                    {fa
                      ? "پیش از روز اول است. زمان قرار را جداگانه هماهنگ کنید."
                      : "Before the new start. Rebook this separately."}
                  </p>
                )}
              </Alert>
            ))}
            <h3 className="border-t pt-3 font-semibold">
              {fa ? "قراردادهای امضاشده" : "Signed terms"} · {review.signed.length}
            </h3>
            {review.signed.map((item) => (
              <p key={item.id}>
                {fa ? "شروع قرارداد بدون تغییر" : "Contract start stays"} · <Day value={item.term_start} />
              </p>
            ))}
            {review.signed.some((item) => item.term_start && item.term_start !== day) && (
              <Alert tone="warning">
                {fa
                  ? "تاریخ قرارداد متفاوت است. اصلاح قرارداد را جداگانه پیگیری کنید."
                  : "The contract date differs. Review any amendment separately."}
              </Alert>
            )}
            <div className="flex flex-wrap gap-2">
              <Button type="button" onClick={() => request(review)} loading={busy}>
                {fa ? "تأیید تغییر تاریخ" : "Confirm date change"}
              </Button>
              <Button type="button" variant="outline" disabled={busy} onClick={() => change(current)}>
                {fa ? "انصراف" : "Cancel"}
              </Button>
            </div>
          </section>
        )}
      </CardContent>
    </Card>
  );
}
