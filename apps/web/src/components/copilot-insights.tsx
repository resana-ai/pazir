import "server-only";
import { cookies } from "next/headers";
import { CopilotBriefing } from "@/components/copilot-briefing";
import { CopilotLauncher } from "@/components/copilot-launcher";
import { SESSION_COOKIE } from "@/lib/constants";
import { loadBriefing } from "@/lib/briefing-core";
import { copilotUrl, hireCopilotUrl } from "@/lib/copilot";
import { getMe } from "@/lib/session";

export { BriefingSkeleton } from "@/components/copilot-briefing";

export async function CopilotInsights({ product, locale }: { product: string; locale: string }) {
  const launcher = hireCopilotUrl();
  const copilot = copilotUrl();
  if (!launcher && !copilot) return null;
  const me = await getMe();
  if (!me?.org_id) return null;
  if (launcher) return <CopilotLauncher base={launcher} org={me.org_id} locale={locale} />;
  if (!copilot) return null;
  const lang = locale === "fa" ? "fa" : "en";
  const token = (await cookies()).get(SESSION_COOKIE)?.value ?? "";
  const briefing = await loadBriefing(token, me.org_id, product, lang);
  if (!briefing) return null;
  return <CopilotBriefing briefing={briefing} copilot={copilot} product={product} lang={lang} />;
}
