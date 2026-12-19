import { NextResponse } from "next/server";
import { BASE_PATH, SESSION_COOKIE } from "@/lib/constants";
import { appUrl, env } from "@/lib/env";
import { discover } from "@/lib/oidc";

/**
 * Sign out here and at Resana Core, so the next person at a shared computer cannot walk back in:
 * the session cookie goes, and with it every view of personal data in this browser; Core ends its
 * own session and sends the browser to the signed-out page (registered for this client, exactly).
 */
export async function POST() {
  const signedOut = appUrl("/signed-out");
  const { end_session_endpoint } = await discover().catch(() => ({ end_session_endpoint: undefined }));
  let target = signedOut;
  if (end_session_endpoint) {
    const logout = new URL(end_session_endpoint);
    logout.searchParams.set("post_logout_redirect_uri", signedOut);
    logout.searchParams.set("client_id", env().OIDC_CLIENT_ID);
    target = logout.toString();
  }
  const response = NextResponse.redirect(target, { status: 303 });
  response.cookies.delete({ name: SESSION_COOKIE, path: BASE_PATH });
  response.headers.set("Clear-Site-Data", '"cache", "storage"');
  return response;
}
