import "server-only";
import { cache } from "react";
import type { QueueCounts } from "@/components/shell";
import { api } from "./api/client";

/** Counters for the menu: drafts (HR only), signatures, my open tasks and open probation reviews. */
export const queueCounts = cache(async (hr: boolean, signatory = false): Promise<QueueCounts> => {
  const client = await api();
  const [drafts, signatures, tasks, probation] = await Promise.all([
    hr ? client.GET("/v1/drafts", { params: { query: { limit: 1 } } }) : Promise.resolve(null),
    signatory ? client.GET("/v1/signatures/pending", { params: { query: { limit: 1 } } }) : Promise.resolve(null),
    client.GET("/v1/tasks", { params: { query: { mine: true, status: ["pending"], include_total: true, limit: 1 } } }),
    client.GET("/v1/probation-reviews", {
      params: { query: { status: ["open", "awaiting_decision"], offset: 0, limit: 1 } },
    }),
  ]);
  return {
    drafts: drafts?.data?.count,
    signatures: signatures?.data?.count,
    tasks: tasks.data?.total ?? (tasks.data?.next_cursor ? undefined : tasks.data?.items.length),
    probation: probation.data?.total ?? (probation.data?.next_cursor ? undefined : probation.data?.items.length),
  };
});
