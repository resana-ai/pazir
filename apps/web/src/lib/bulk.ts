/**
 * Bulk contract sends (`/v1/contracts/bulk-send`): HR previews the full list with every contract's
 * checks, confirms exactly that list once, and the journeys worker sends them one by one, keeping
 * a result for each. The API types the list and results as free-form objects; this narrows them.
 */
export interface BulkRecipient {
  contractId: string;
  newHireId: string | null;
  name: string;
  kind: string;
  startDate: string | null;
  mobile: string | null;
  /** Checks of the preview: an empty list means the contract will be sent. */
  errors: string[];
  /** After sending: sent, skipped (did not pass the checks) or failed with an error. */
  result: "sent" | "skipped" | "failed" | null;
  error: string | null;
}

export interface BulkBatchView {
  status: string;
  contract_ids: string[];
  preview: Record<string, unknown>[];
  results: Record<string, unknown>[];
}

const text = (value: unknown): string | null => (typeof value === "string" && value ? value : null);
const RESULTS = ["sent", "skipped", "failed"] as const;

/** One row per contract of the batch, in the order HR chose them. */
export function recipients(batch: Pick<BulkBatchView, "contract_ids" | "preview" | "results">): BulkRecipient[] {
  const preview = new Map(batch.preview.map((row) => [text(row.contract_id), row]));
  const results = new Map(batch.results.map((row) => [text(row.contract_id), row]));
  return batch.contract_ids.map((contractId) => {
    const row = preview.get(contractId) ?? {};
    const outcome = results.get(contractId);
    const errors = Array.isArray(row.errors) ? row.errors.filter((e): e is string => typeof e === "string") : [];
    if (!errors.length && (row.ok !== true || !Array.isArray(row.errors) || row.errors.length)) {
      errors.push("not_found");
    }
    return {
      contractId,
      newHireId: text(row.new_hire_id),
      name: text(row.name) ?? contractId,
      kind: text(row.kind) ?? "",
      startDate: text(row.start_date),
      mobile: text(row.mobile_masked),
      errors,
      result: RESULTS.find((r) => r === outcome?.status) ?? null,
      error: text(outcome?.error),
    };
  });
}

export interface BulkProgress {
  total: number;
  /** Contracts that passed the preview's checks. */
  ready: number;
  blocked: number;
  sent: number;
  failed: number;
  skipped: number;
  /** Contracts with a result, out of `total`, as a whole percentage. */
  percent: number;
  done: boolean;
}

export function bulkProgress(batch: BulkBatchView): BulkProgress {
  const rows = recipients(batch);
  const count = (result: BulkRecipient["result"]) => rows.filter((r) => r.result === result).length;
  const total = rows.length;
  const finished = rows.filter((r) => r.result !== null).length;
  const ready = rows.filter((r) => r.errors.length === 0).length;
  return {
    total,
    ready,
    blocked: total - ready,
    sent: count("sent"),
    failed: count("failed"),
    skipped: count("skipped"),
    percent: total ? Math.round((finished / total) * 100) : 0,
    done: batch.status === "completed",
  };
}

/**
 * The current step of a batch among preview → confirm → send: a previewed list waits for HR's
 * confirmation, a queued one is being sent, a completed one has a result for every contract.
 */
export function bulkStep(status: string): number {
  return ({ previewed: 1, queued: 2, completed: 3 } as Record<string, number>)[status] ?? 0;
}

export type PreviewSelection = {
  ids: string[];
  channels: string[];
  message?: string;
  deadline?: string;
};

/** Restore only a live, unconfirmed review. The picker intersects this with current availability. */
export function previewSelection(
  batch: BulkBatchView & {
    channels: string[];
    signing_deadline?: string | null;
    message?: string | null;
    confirmed_at?: string | null;
  },
): PreviewSelection | undefined {
  if (batch.status !== "previewed" || batch.confirmed_at) return undefined;
  return {
    ids: recipients(batch)
      .filter((row) => !row.errors.length && !row.result)
      .map((row) => row.contractId),
    channels: batch.channels,
    deadline: batch.signing_deadline ?? undefined,
    message: batch.message ?? undefined,
  };
}
