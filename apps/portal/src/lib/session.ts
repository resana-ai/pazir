import "server-only";
import { cookies } from "next/headers";
import { cache } from "react";
import { api } from "./api/client";
import type { components } from "./api/schema";
import { SESSION_COOKIE } from "./constants";

export async function hasSession(): Promise<boolean> {
  return (await cookies()).has(SESSION_COOKIE);
}

export type PortalState = { kind: "signed-out" } | { kind: "no-invitation" } | { kind: "ready"; me: PortalMe };

/** Who is signed in and which new-hire file they claimed (the API finds it from the token). */
export const portalState = cache(async (): Promise<PortalState> => {
  if (!(await hasSession())) return { kind: "signed-out" };
  const { data, response } = await (await api()).GET("/v1/portal/me");
  if (response.status === 401) return { kind: "signed-out" };
  if (response.status === 404) return { kind: "no-invitation" };
  if (!data) throw new Error(`Could not load onboarding (${response.status})`);
  return { kind: "ready", me: data };
});

export type PortalMe = components["schemas"]["PortalMe"];
