"use client";

import { Button } from "@resana/ui/button";
import { Input } from "@resana/ui/input";
import { Bookmark, Link2, X } from "lucide-react";
import { useState } from "react";
import { Link, useRouter } from "@/i18n/navigation";
import type { components } from "@/lib/api/schema";
import { pinHireView, unpinHireView } from "./pin-actions";

type Filters = components["schemas"]["HireFilters"];
type Props = { fa: boolean; pins?: components["schemas"]["PinOut"][]; filters: Filters };

function params(filters: Filters, shared = false) {
  const result = new URLSearchParams();
  for (const key of ["stage", "readiness", "start_from", "start_to"] as const) {
    if (filters[key]) result.set(key, filters[key]);
  }
  if (!shared) {
    for (const key of ["q", "department", "location"] as const) {
      if (filters[key]) result.set(key, filters[key]);
    }
  }
  return result;
}

export function PinnedViews({ fa, pins, filters }: Props) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [name, setName] = useState("");
  const [notice, setNotice] = useState("");
  const failed = fa ? "عملیات انجام نشد. دوباره تلاش کنید." : "Could not save changes. Try again.";
  async function save(id?: string) {
    if (busy) return;
    setBusy(true);
    setNotice("");
    try {
      const ok = id ? await unpinHireView(id) : await pinHireView({ name: name.trim(), filters });
      if (!ok) setNotice(failed);
      else if (!id) setName("");
    } catch {
      setNotice(failed);
    } finally {
      setBusy(false);
    }
  }
  async function share() {
    const url = new URL(window.location.pathname, window.location.origin);
    url.search = params(filters, true).toString();
    try {
      await navigator.clipboard.writeText(url.href);
      setNotice(fa ? "پیوند بدون متن جست‌وجو کپی شد." : "Link copied without private search text.");
    } catch {
      setNotice(
        fa ? "کپی نشد. اجازهٔ دسترسی به کلیپ‌بورد را بررسی کنید." : "Check clipboard permissions and try again.",
      );
    }
  }
  return (
    <details className="mb-5 border-b border-line pb-3 text-sm">
      <summary className="w-fit cursor-pointer font-medium">{fa ? "نماهای سنجاق‌شدهٔ من" : "My pinned views"}</summary>
      <div className="mt-3 flex flex-wrap gap-2">
        {pins?.map((pin) => (
          <span key={pin.id} className="inline-flex min-w-0 max-w-full items-center rounded-lg border border-line">
            <Link
              href={{ pathname: "/new-hires", query: Object.fromEntries(params(pin.filters)) }}
              prefetch={false}
              className="truncate px-3 py-2 font-medium hover:underline"
            >
              <bdi>{pin.name}</bdi>
            </Link>
            <Button
              variant="ghost"
              size="icon"
              disabled={busy}
              onClick={() => save(pin.id)}
              aria-label={(fa ? "حذف " : "Unpin ") + pin.name}
            >
              <X aria-hidden className="size-4" />
            </Button>
          </span>
        ))}
        {!pins && (
          <Button variant="outline" onClick={() => router.refresh()}>
            {fa ? "تلاش دوباره" : "Retry"}
          </Button>
        )}
      </div>
      <form
        className="mt-3 flex flex-wrap items-center gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          if (name.trim()) void save();
        }}
      >
        <Input
          aria-label={fa ? "نام نما" : "View name"}
          placeholder={fa ? "نام نما" : "View name"}
          value={name}
          maxLength={100}
          onChange={(e) => setName(e.target.value)}
          className="sm:max-w-xs"
        />
        <Button disabled={!name.trim() || busy} type="submit">
          <Bookmark aria-hidden />
          {fa ? "ثبت نما" : "Pin view"}
        </Button>
        <Button variant="outline" type="button" onClick={share}>
          <Link2 aria-hidden />
          {fa ? "کپی پیوند فیلترها" : "Copy filter link"}
        </Button>
      </form>
      <p className="mt-2 text-xs text-muted">
        {fa
          ? "نما فقط برای شماست. پیوند فقط مرحله، آمادگی و تاریخ‌های اعمال‌شده را دارد."
          : "Your pins are private. Links share only the applied stage, readiness and dates."}
      </p>
      <span role="status">{notice}</span>
    </details>
  );
}
