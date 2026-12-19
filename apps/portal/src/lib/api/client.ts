import "server-only";
import { cookies } from "next/headers";
import { getLocale } from "next-intl/server";
import createClient from "openapi-fetch";
import { SESSION_COOKIE } from "../constants";
import { env } from "../env";
import type { paths } from "./schema";

/** Typed client for the portal endpoints (`/v1/portal/*`): the new hire's own token, no organisation. */
export async function api() {
  const token = (await cookies()).get(SESSION_COOKIE)?.value;
  const headers: Record<string, string> = { "Accept-Language": await getLocale() };
  if (token) headers.Authorization = `Bearer ${token}`;
  return createClient<paths>({ baseUrl: env().API_INTERNAL_URL, headers });
}

export async function bearer(): Promise<string | undefined> {
  return (await cookies()).get(SESSION_COOKIE)?.value;
}
