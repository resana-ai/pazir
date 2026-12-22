import type { NextRequest } from "next/server";
import { api } from "@/lib/api/client";
import { loginForDownload } from "@/lib/login";
import { parseKinds } from "@/lib/calendar";

const DAY = /^\d{4}-\d{2}-\d{2}$/;

/**
 * The team calendar of a window of days as an `.ics` file, streamed from the API with the person's
 * own session, so a calendar application gets exactly the days this person may see in the panel.
 */
export async function GET(request: NextRequest) {
  const query = new URL(request.url).searchParams;
  const from = query.get("from") ?? "";
  const to = query.get("to") ?? "";
  if (!DAY.test(from) || !DAY.test(to)) {
    return Response.json({ type: "about:blank", title: "Not found", status: 404 }, { status: 404 });
  }
  const kinds = query.get("kinds");
  const { data, error, response } = await (
    await api()
  ).GET("/v1/calendar.ics", {
    params: { query: { from, to, kinds: kinds ? parseKinds(kinds) : undefined } },
    parseAs: "stream",
  });
  if (response.status === 401) return loginForDownload(request, "/calendar");
  if (!response.ok || !data) {
    return Response.json(error ?? { title: response.statusText, status: response.status }, {
      status: response.status,
      headers: { "Cache-Control": "no-store" },
    });
  }
  return new Response(data, {
    headers: {
      "Content-Type": "text/calendar; charset=utf-8",
      "Content-Disposition":
        response.headers.get("content-disposition") ?? `attachment; filename="pazira-${from}-${to}.ics"`,
      "Cache-Control": "no-store",
    },
  });
}
