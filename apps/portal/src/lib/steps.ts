import "server-only";
import { redirect as goTo } from "next/navigation";
import { redirect } from "@/i18n/navigation";
import { loginForRequest } from "./login";
import { type PortalMe, portalState } from "./session";

/** Where each step of `/v1/portal/me` is completed. */
export const STEP_PATHS: Record<string, string> = {
  offer: "/offer",
  contract_info: "/profile",
  contract: "/contract",
  profile: "/profile",
  bank: "/bank",
  documents: "/documents",
  equipment: "/equipment",
  first_week: "/first-week",
  team: "/team",
  check_ins: "/",
};

/** The claimed new hire, sent to the consent page first while consent is missing. */
export async function requireMe(locale: string, { consentPage = false } = {}): Promise<PortalMe> {
  const state = await portalState();
  if (state.kind !== "ready") return goTo(await loginForRequest(locale));
  if (state.me.consent_required && !consentPage) return redirect({ href: "/consent", locale });
  return state.me;
}
