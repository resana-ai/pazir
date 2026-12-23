"use client";

import { Spinner } from "@resana/ui/button";
import { useEffect } from "react";
import { useRouter } from "@/i18n/navigation";

/** Re-reads the page every few seconds while background work runs, and says so politely. */
export function AutoRefresh({ label, every = 3000 }: { label: string; every?: number }) {
  const router = useRouter();
  useEffect(() => {
    const timer = setInterval(() => router.refresh(), every);
    return () => clearInterval(timer);
  }, [router, every]);
  return (
    <p role="status" className="flex items-center gap-2 text-sm text-muted">
      <Spinner /> {label}
    </p>
  );
}
