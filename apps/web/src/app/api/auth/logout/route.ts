import { NextResponse } from "next/server";
import { ORG_COOKIE, SESSION_COOKIE } from "@/lib/constants";
import { env } from "@/lib/env";
import { discover } from "@/lib/oidc";

/**
 * Sign out here and at Resana Core: Core ends its session and sends the browser back to the panel's
 * home, the post-logout address registered for this client (it must match exactly).
 */
export async function POST() {
  const { APP_URL, OIDC_CLIENT_ID } = env();
  const home = new URL("/", APP_URL).toString();
  const { end_session_endpoint } = await discover().catch(() => ({ end_session_endpoint: undefined }));
  let target = home;
  if (end_session_endpoint) {
    const logout = new URL(end_session_endpoint);
    logout.searchParams.set("post_logout_redirect_uri", home);
    logout.searchParams.set("client_id", OIDC_CLIENT_ID);
    target = logout.toString();
  }
  const response = NextResponse.redirect(target, { status: 303 });
  response.cookies.delete(SESSION_COOKIE);
  response.cookies.delete(ORG_COOKIE);
  return response;
}
