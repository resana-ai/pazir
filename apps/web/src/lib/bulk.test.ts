import { describe, expect, it } from "vitest";
import { type BulkBatchView, bulkProgress, bulkStep, previewSelection, recipients } from "./bulk";

const batch: BulkBatchView = {
  status: "completed",
  contract_ids: ["ct_1", "ct_2", "ct_3", "ct_4"],
  preview: [
    {
      contract_id: "ct_1",
      new_hire_id: "nh_1",
      name: "مهسا یزدانی",
      kind: "temporary",
      start_date: "2026-11-12",
      mobile_masked: "0913***0101",
      ok: true,
      errors: [],
    },
    {
      contract_id: "ct_2",
      new_hire_id: "nh_2",
      name: "کاوه رستمی",
      kind: "temporary",
      start_date: "2026-11-12",
      ok: true,
      errors: [],
    },
    {
      contract_id: "ct_3",
      new_hire_id: "nh_3",
      name: "پریا شاکری",
      kind: "permanent",
      ok: false,
      errors: ["pdf_not_ready", 7],
    },
    { contract_id: "ct_4", ok: false, errors: ["not_found"] },
  ],
  results: [
    { contract_id: "ct_1", status: "sent" },
    { contract_id: "ct_2", status: "failed", error: "mobile-mismatch" },
    { contract_id: "ct_3", status: "skipped" },
    { contract_id: "ct_4", status: "exploded" },
  ],
};

describe("bulk contract sends", () => {
  it("joins the preview and the results per contract, in the chosen order", () => {
    expect(recipients(batch)).toEqual([
      {
        contractId: "ct_1",
        newHireId: "nh_1",
        name: "مهسا یزدانی",
        kind: "temporary",
        startDate: "2026-11-12",
        mobile: "0913***0101",
        errors: [],
        result: "sent",
        error: null,
      },
      expect.objectContaining({ contractId: "ct_2", result: "failed", error: "mobile-mismatch", mobile: null }),
      expect.objectContaining({ contractId: "ct_3", errors: ["pdf_not_ready"], result: "skipped", startDate: null }),
      expect.objectContaining({ contractId: "ct_4", name: "ct_4", kind: "", result: null, newHireId: null }),
    ]);
    expect(recipients({ contract_ids: ["ct_9"], preview: [], results: [] })[0]).toMatchObject({
      name: "ct_9",
      errors: ["not_found"],
      result: null,
    });
  });

  it("counts what was sent, failed and skipped, and how far it got", () => {
    expect(bulkProgress(batch)).toEqual({
      total: 4,
      ready: 2,
      blocked: 2,
      sent: 1,
      failed: 1,
      skipped: 1,
      percent: 75,
      done: true,
    });
    expect(bulkProgress({ ...batch, status: "queued", results: [] })).toMatchObject({ percent: 0, done: false });
    expect(bulkProgress({ status: "previewed", contract_ids: [], preview: [], results: [] }).percent).toBe(0);
  });

  it("places a batch on preview → confirm → send", () => {
    expect([bulkStep("previewed"), bulkStep("queued"), bulkStep("completed"), bulkStep("unknown")]).toEqual([
      1, 2, 3, 0,
    ]);
  });
});

it("only restores previewed recipients with an explicit approval and no errors", () => {
  const review = { ...batch, channels: ["email"], results: [], status: "previewed" };
  expect(previewSelection(review)?.ids).toEqual(["ct_1", "ct_2"]);
  expect(previewSelection({ ...review, status: "queued" })).toBeUndefined();
  expect(previewSelection({ ...review, confirmed_at: "2026-12-25" })).toBeUndefined();
  expect(previewSelection({ ...review, preview: [{ contract_id: "ct_1", errors: [] }] })?.ids).toEqual([]);
});
