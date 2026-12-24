import "server-only";
import { cookies } from "next/headers";
import { getLocale } from "next-intl/server";
import createClient from "openapi-fetch";
import { cache } from "react";
import { ORG_COOKIE, SESSION_COOKIE } from "../constants";
import { env } from "../env";
import type { paths } from "./schema";

async function baseHeaders(): Promise<Record<string, string>> {
  const token = (await cookies()).get(SESSION_COOKIE)?.value;
  const headers: Record<string, string> = { "Accept-Language": await getLocale() };
  if (token) headers.Authorization = `Bearer ${token}`;
  return headers;
}

/** The organisation chosen in this browser, else the person's first one (as `/v1/me` reports it). */
export const activeOrg = cache(async (): Promise<string | undefined> => {
  const chosen = (await cookies()).get(ORG_COOKIE)?.value;
  if (chosen) return chosen;
  const client = createClient<paths>({ baseUrl: env().API_INTERNAL_URL, headers: await baseHeaders() });
  const { data } = await client.GET("/v1/me");
  return data?.org_id ?? undefined;
});

/**
 * Typed client for this product's API, generated from its OpenAPI (handbook §6.1, §7.7).
 * Runs on the server only: the access token stays in an httpOnly cookie and never reaches JS.
 */
export async function api() {
  const headers = await baseHeaders();
  const org = await activeOrg();
  if (org) headers["X-Resana-Org"] = org;
  return createClient<paths>({ baseUrl: env().API_INTERNAL_URL, headers });
}

export type Api = Awaited<ReturnType<typeof api>>;
