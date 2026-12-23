import "server-only";
import { coreBase } from "@/components/company-theme";
import { type Briefing, sanitize } from "@/lib/briefing";

/** This product's briefing from the previous Core's copilot, as the person (their own token). */
export async function loadBriefing(
  token: string,
  orgId: string,
  product: string,
  lang: "fa" | "en",
): Promise<Briefing | null> {
  const base = coreBase();
  if (!base || !token) return null;
  try {
    const response = await fetch(
      `${base}/platform/v1/copilot/briefing?${new URLSearchParams({ product, locale: lang })}`,
      {
        headers: { Authorization: `Bearer ${token}`, "X-Resana-Org": orgId },
        cache: "no-store",
        signal: AbortSignal.timeout(15000),
      },
    );
    return response.ok ? sanitize(await response.json()) : null;
  } catch {
    return null;
  }
}
