import type { NextRequest } from "next/server";
import { api } from "@/lib/api/client";
import { loginForDownload } from "@/lib/login";

/**
 * The personnel file of one new hire as a ZIP (contract and signing trail, letters, data, equipment
 * receipt; no sensitive part), streamed from the API with the person's own session. The API checks
 * that the caller is HR and writes the export to the audit log.
 */
export async function GET(request: NextRequest, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!/^[\w-]+$/.test(id)) {
    return Response.json({ type: "about:blank", title: "Not found", status: 404 }, { status: 404 });
  }
  const { data, error, response } = await (
    await api()
  ).GET("/v1/new-hires/{new_hire_id}/export", {
    params: { path: { new_hire_id: id } },
    parseAs: "stream",
  });
  if (response.status === 401) return loginForDownload(request, `/new-hires/${id}`);
  if (!response.ok || !data) {
    return Response.json(error ?? { title: response.statusText, status: response.status }, {
      status: response.status,
      headers: { "Cache-Control": "no-store" },
    });
  }
  return new Response(data, {
    headers: {
      "Content-Type": "application/zip",
      "Content-Disposition":
        response.headers.get("content-disposition") ?? `attachment; filename="personnel-file-${id}.zip"`,
      "Cache-Control": "no-store",
    },
  });
}
