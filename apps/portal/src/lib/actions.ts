"use server";

import { revalidatePath } from "next/cache";
import { type ActionResult, type Answer, resultOf } from "./action-result";
import { api } from "./api/client";
import { emergencyContact, idempotencyKey as key, text, uploadType } from "./form";

/**
 * Server actions of the new-hire portal: each one calls `/v1/portal/*` with the new hire's own
 * session, sends an Idempotency-Key with every POST and returns a small result for the screen.
 */

async function settle(request: Promise<Answer>): Promise<ActionResult> {
  const result = resultOf(await request);
  if (result.ok) revalidatePath("/", "layout");
  return result;
}

export async function claimInvitation(code: string): Promise<ActionResult> {
  return settle((await api()).POST("/v1/portal/claim", { headers: key(), body: { code } }));
}

export async function giveConsent(version: string): Promise<ActionResult> {
  return settle((await api()).POST("/v1/portal/consent", { headers: key(), body: { accepted: true, version } }));
}

export async function acceptOffer(): Promise<ActionResult> {
  return settle((await api()).POST("/v1/portal/offer/accept", { headers: key() }));
}

export async function declineOffer(reason: string): Promise<ActionResult> {
  return settle((await api()).POST("/v1/portal/offer/decline", { headers: key(), body: { reason: reason || null } }));
}

export async function contractChallenge(contractId: string, sha: string): Promise<ActionResult> {
  return settle(
    (await api()).POST("/v1/portal/contract/challenge", {
      headers: key(),
      body: { contract_id: contractId, document_sha256: sha, viewed_to_end: true },
    }),
  );
}

/** The signature covers exactly the text read (its SHA-256), with the code texted for `challengeId`. */
export async function signContract(
  contractId: string,
  sha: string,
  challengeId: string,
  code: string,
): Promise<ActionResult> {
  return settle(
    (await api()).POST("/v1/portal/contract/sign", {
      headers: key(),
      body: { contract_id: contractId, challenge_id: challengeId, code, document_sha256: sha },
    }),
  );
}

export async function requestChange(contractId: string, message: string): Promise<ActionResult> {
  return settle(
    (await api()).POST("/v1/portal/contract/change-request", {
      headers: key(),
      body: { contract_id: contractId, kind: "request_change", message },
    }),
  );
}

export async function contractPdf(): Promise<ActionResult> {
  const { data, error, response } = await (await api()).GET("/v1/portal/contract/pdf");
  if (data) return { ok: true, data: { url: data.url } };
  return settle(Promise.resolve({ error, response }));
}

export async function saveProfile(_: ActionResult, form: FormData): Promise<ActionResult> {
  return settle(
    (await api()).PUT("/v1/portal/profile", {
      body: {
        name_on_card: text(form, "name_on_card"),
        father_name: text(form, "father_name"),
        national_id: text(form, "national_id"),
        birth_date: text(form, "birth_date"),
        address: text(form, "address"),
        postal_code: text(form, "postal_code"),
        emergency_contact: emergencyContact(form),
      },
    }),
  );
}

export async function saveBank(_: ActionResult, form: FormData): Promise<ActionResult> {
  return settle(
    (await api()).PUT("/v1/portal/bank-account", {
      body: { sheba: text(form, "sheba") ?? "", holder_name: text(form, "holder_name") },
    }),
  );
}

export async function startUpload(
  documentId: string,
  filename: string,
  contentType: string,
  size: number,
): Promise<ActionResult> {
  return settle(
    (await api()).POST("/v1/portal/documents", {
      headers: key(),
      body: {
        document_id: documentId,
        filename,
        content_type: uploadType(contentType),
        size,
      },
    }),
  );
}

export async function completeUpload(uploadId: string): Promise<ActionResult> {
  return settle(
    (await api()).POST("/v1/portal/uploads/{upload_id}/complete", {
      params: { path: { upload_id: uploadId } },
      headers: key(),
    }),
  );
}

export async function acknowledgeEquipment(itemId: string, challengeId?: string, code?: string): Promise<ActionResult> {
  return settle(
    (await api()).POST("/v1/portal/equipment/{item_id}/acknowledge", {
      params: { path: { item_id: itemId } },
      headers: key(),
      body: { challenge_id: challengeId ?? null, code: code ?? null },
    }),
  );
}

export async function answerCheckin(
  id: string,
  answers: Record<string, unknown>,
  share: boolean,
): Promise<ActionResult> {
  return settle(
    (await api()).POST("/v1/portal/check-ins/{checkin_id}", {
      params: { path: { checkin_id: id } },
      headers: key(),
      body: { answers, share_with_manager: share },
    }),
  );
}

export async function requestMyData(kind: "export" | "erase"): Promise<ActionResult> {
  return settle((await api()).POST("/v1/portal/data-request", { headers: key(), body: { kind } }));
}

/** Ask Pazira: a question in the new hire's own words, answered from the company handbook. */
export async function askPazira(question: string, locale: "fa" | "en"): Promise<ActionResult> {
  return resultOf(await (await api()).POST("/v1/portal/ask", { body: { question, locale } }));
}

export async function changePersonalTask(taskId: string, status: "done" | "pending"): Promise<ActionResult> {
  if (!/^tsk_[0-9A-Z]{26}$/.test(taskId)) return { ok: false };
  return settle(
    (await api()).PATCH("/v1/portal/tasks/{task_id}", {
      params: { path: { task_id: taskId } },
      body: { status },
    }),
  );
}
