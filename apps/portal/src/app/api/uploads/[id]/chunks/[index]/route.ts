import type { NextRequest } from "next/server";
import { bearer } from "@/lib/api/client";
import { env } from "@/lib/env";

/**
 * One chunk of a resumable upload, forwarded to the API with the session's token (the browser
 * never holds it). The API checks the chunk's index, size and the upload's owner.
 */
export async function PUT(request: NextRequest, { params }: { params: Promise<{ id: string; index: string }> }) {
  const { id, index } = await params;
  const token = await bearer();
  if (!token) return Response.json({ type: "about:blank", title: "Sign in again", status: 401 }, { status: 401 });
  if (!/^[\w-]+$/.test(id) || !/^\d+$/.test(index)) {
    return Response.json({ type: "about:blank", title: "Not found", status: 404 }, { status: 404 });
  }
  const upstream = await fetch(`${env().API_INTERNAL_URL}/v1/portal/uploads/${id}/chunks/${index}`, {
    method: "PUT",
    headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/octet-stream" },
    body: await request.arrayBuffer(),
    cache: "no-store",
  });
  return new Response(upstream.body, {
    status: upstream.status,
    headers: {
      "Content-Type": upstream.headers.get("content-type") ?? "application/json",
      "Cache-Control": "no-store",
    },
  });
}
