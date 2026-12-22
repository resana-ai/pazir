"use server";

import { refresh } from "next/cache";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export async function pinHireView(body: components["schemas"]["Pin"]) {
  const { response } = await (
    await api()
  ).POST("/v1/saved-hire-views", {
    body,
    headers: { "Idempotency-Key": crypto.randomUUID() },
  });
  if (response.ok) refresh();
  return response.ok;
}

export async function unpinHireView(id: string) {
  if (typeof id !== "string" || !/^view_[a-zA-Z0-9]+$/.test(id)) return false;
  const { response } = await (
    await api()
  ).DELETE("/v1/saved-hire-views/{view_id}", {
    params: { path: { view_id: id } },
  });
  if (response.ok || response.status === 404) refresh();
  return response.ok || response.status === 404;
}
