"use server";

import { revalidatePath } from "next/cache";
import { type ActionResult, type Answer, resultOf } from "./action-result";
import { api } from "./api/client";
import {
  articleSlug,
  channels,
  idempotencyKey as key,
  insuranceDay,
  list,
  oneOf,
  optional,
  rials,
  text,
  workplaces,
} from "./form";
import { canCopyTemplate } from "./template-access";
import { LETTER_KINDS } from "./letters";
import { getMe, roles as permissions } from "./session";

/**
 * Server actions of the HR panel. Each one calls the API with the person's own session (the token
 * never reaches the browser), sends an Idempotency-Key with every POST and returns a small result
 * the form or button turns into a message. Pages are dynamic, so revalidating "/" refreshes them.
 */

async function settle(request: Promise<Answer>): Promise<ActionResult> {
  const result = resultOf(await request);
  if (result.ok) revalidatePath("/", "layout");
  return result;
}

const KINDS = ["temporary", "permanent", "part_time", "probation"] as const;
const WITHDRAW = [
  "offer_declined",
  "contract_declined",
  "no_show",
  "candidate_withdrew",
  "employer_cancelled",
] as const;
const EQUIPMENT = ["laptop", "phone", "sim_card", "access_card", "uniform", "other"] as const;
const DECISIONS = ["confirm", "not_confirm", "extend"] as const;

// --- new hires -------------------------------------------------------------------------------------

export async function createHire(_: ActionResult, form: FormData): Promise<ActionResult> {
  return settle(
    (await api()).POST("/v1/new-hires", {
      headers: key(form),
      body: {
        name_fa: text(form, "name_fa"),
        mobile: text(form, "mobile"),
        email: optional(form, "email"),
        position_title: text(form, "position_title"),
        department: optional(form, "department"),
        workplace_id: optional(form, "workplace_id"),
        start_date: text(form, "start_date"),
        employment_kind: oneOf(text(form, "employment_kind"), KINDS, "temporary"),
        manager_user_id: optional(form, "manager_user_id"),
        buddy_user_id: optional(form, "buddy_user_id"),
        language: oneOf(text(form, "language"), ["fa", "en"] as const, "fa"),
      },
    }),
  );
}

export async function reviseStart(
  id: string,
  start: string,
  confirmed?: { version: number; digest: string },
): Promise<ActionResult> {
  const request = (await api()).POST("/v1/new-hires/{new_hire_id}/start-date", {
    params: { path: { new_hire_id: id } },
    headers: { ...key(), ...(confirmed ? { "If-Match": `"${confirmed.version}"` } : {}) },
    body: { start_date: start, preview_sha256: confirmed?.digest },
  });
  return confirmed ? settle(request) : resultOf(await request);
}

export async function inviteHire(id: string): Promise<ActionResult> {
  return settle(
    (await api()).POST("/v1/new-hires/{new_hire_id}/invite", {
      params: { path: { new_hire_id: id } },
      headers: key(),
      body: {},
    }),
  );
}

export async function withdrawHire(id: string, reason: string): Promise<ActionResult> {
  return settle(
    (await api()).POST("/v1/new-hires/{new_hire_id}/withdraw", {
      params: { path: { new_hire_id: id } },
      headers: key(),
      body: { reason: oneOf(reason, WITHDRAW, "candidate_withdrew") },
    }),
  );
}

export async function confirmDraft(id: string): Promise<ActionResult> {
  return settle(
    (await api()).POST("/v1/new-hires/{new_hire_id}/confirm", {
      params: { path: { new_hire_id: id } },
      headers: key(),
      body: {},
    }),
  );
}

export async function discardDraft(id: string): Promise<ActionResult> {
  return settle((await api()).DELETE("/v1/new-hires/{new_hire_id}", { params: { path: { new_hire_id: id } } }));
}

/**
 * The CSV import: `dry_run` "true" checks every row and saves nothing; "false" sends the same file
 * again and creates the valid rows as drafts. The result is the API's row-by-row report.
 */
export async function importNewHires(form: FormData): Promise<ActionResult> {
  const file = form.get("file");
  if (!(file instanceof File)) return { ok: false, code: "file_required" };
  const dryRun = form.get("dry_run") !== "false";
  const payload = new FormData();
  payload.set("file", file, file.name);
  payload.set("dry_run", String(dryRun));
  return settle(
    (await api()).POST("/v1/new-hires/import", {
      headers: key(form),
      body: { file: file.name, dry_run: dryRun }, // typed shape; the multipart form above is what is sent
      bodySerializer: () => payload,
    }),
  );
}

/** Portal invitations for several new hires at once, with a result for each one. */
export async function inviteHires(ids: string[]): Promise<ActionResult> {
  return settle(
    (await api()).POST("/v1/new-hires/bulk", {
      headers: key(),
      body: { new_hire_ids: ids.slice(0, 200), action: "invite" },
    }),
  );
}

// --- contract templates: legal review ---------------------------------------------------------------

export async function copyBaseTemplate(
  base: string,
  workspace: string,
  user: string,
  _: ActionResult,
  form: FormData,
): Promise<ActionResult> {
  if (!canCopyTemplate(await getMe(), workspace, user)) return { ok: false, code: "access" };
  const client = await api();
  const response = await client
    .POST("/v1/contract-templates", {
      body: { base_template_id: base },
      headers: key(form),
    })
    .catch(() => null);
  if (!response || response.response.status >= 500) return { ok: false, code: "unconfirmed" };
  if (!response.data) {
    const result = resultOf(response);
    return { ok: false, code: result.code ?? "unexpected" };
  }
  const { id, versions, base: original, base_template_id: source } = response.data;
  const draft = versions.find((version) => version.status === "draft");
  if (original || source !== base || !draft) return { ok: false, code: "unexpected" };
  revalidatePath("/", "layout");
  return { ok: true, data: { id, version: draft.id } };
}

async function settleReview(request: Promise<Answer>): Promise<ActionResult> {
  const result = await settle(request);
  if (result.code === "version_conflict" || result.code === "review_recorded") revalidatePath("/", "layout");
  return result;
}

export async function submitVersion(id: string, version: number): Promise<ActionResult> {
  return settleReview(
    (await api()).POST("/v1/template-versions/{version_id}/submit-review", {
      params: { path: { version_id: id } },
      headers: { ...key(), "If-Match": `"${version}"` },
    }),
  );
}

/** The legal reviewer's approval (the API refuses the version's own author). */
export async function approveVersion(id: string, version: number): Promise<ActionResult> {
  return settleReview(
    (await api()).POST("/v1/template-versions/{version_id}/approve", {
      params: { path: { version_id: id } },
      headers: { ...key(), "If-Match": `"${version}"` },
      body: { notes: null },
    }),
  );
}

export async function requestVersionChanges(id: string, version: number, reason: string): Promise<ActionResult> {
  return settleReview(
    (await api()).POST("/v1/template-versions/{version_id}/request-changes", {
      params: { path: { version_id: id } },
      headers: { ...key(), "If-Match": `"${version}"` },
      body: { reason },
    }),
  );
}

// --- letter templates and letters -----------------------------------------------------------------

/** The organisation's own wording of a letter: a draft that goes through legal review. */
export async function createLetterTemplate(_: ActionResult, form: FormData): Promise<ActionResult> {
  return settle(
    (await api()).POST("/v1/letter-templates", {
      headers: key(form),
      body: {
        kind: oneOf(text(form, "kind"), LETTER_KINDS, "welcome"),
        title: text(form, "title"),
        body: text(form, "body"),
      },
    }),
  );
}

/** Edit a draft letter; If-Match keeps two editors from overwriting each other. */
export async function updateLetterTemplate(
  id: string,
  version: number,
  _: ActionResult,
  form: FormData,
): Promise<ActionResult> {
  return settle(
    (await api()).PATCH("/v1/letter-templates/{letter_template_id}", {
      params: { path: { letter_template_id: id } },
      headers: { "If-Match": `"${version}"` },
      body: { title: text(form, "title"), body: text(form, "body") },
    }),
  );
}

/** Submit for review (`in_review`), approve (legal, never the author) or send back (`draft`). */
export async function setLetterStatus(
  id: string,
  version: number,
  status: "draft" | "in_review" | "approved",
): Promise<ActionResult> {
  return settle(
    (await api()).PATCH("/v1/letter-templates/{letter_template_id}", {
      params: { path: { letter_template_id: id } },
      headers: { "If-Match": `"${version}"` },
      body: { status },
    }),
  );
}

/** HR's act: the probation outcome letter from the current template, published to the portal. */
export async function issueProbationLetter(reviewId: string): Promise<ActionResult> {
  return settle(
    (await api()).POST("/v1/probation-reviews/{review_id}/letter", {
      params: { path: { review_id: reviewId } },
      headers: key(),
    }),
  );
}

// --- contracts and signatures ----------------------------------------------------------------------

export async function createContract(hireId: string, _: ActionResult, form: FormData): Promise<ActionResult> {
  const wage = rials(form, "monthly_wage");
  if (wage === null || !text(form, "monthly_wage")) return { ok: false, code: "invalid-wage" };
  return settle(
    (await api()).POST("/v1/new-hires/{new_hire_id}/contracts", {
      params: { path: { new_hire_id: hireId } },
      headers: key(form),
      body: {
        template_version_id: text(form, "template_version_id"),
        variables: { monthly_wage: wage },
        signature_method: "otp",
        paper_copy: false,
      },
    }),
  );
}

export async function approveContract(id: string): Promise<ActionResult> {
  return settle(
    (await api()).POST("/v1/contracts/{contract_id}/approve", {
      params: { path: { contract_id: id } },
      headers: key(),
    }),
  );
}

export async function sendContract(id: string): Promise<ActionResult> {
  return settle(
    (await api()).POST("/v1/contracts/{contract_id}/send", {
      params: { path: { contract_id: id } },
      headers: key(),
      body: {},
    }),
  );
}

export async function remindContract(id: string): Promise<ActionResult> {
  return settle(
    (await api()).POST("/v1/contracts/{contract_id}/remind", { params: { path: { contract_id: id } }, headers: key() }),
  );
}

export async function contractPdf(id: string): Promise<ActionResult> {
  const { data, error, response } = await (
    await api()
  ).GET("/v1/contracts/{contract_id}/pdf", {
    params: { path: { contract_id: id } },
  });
  if (data) return { ok: true, data: { url: data.url } };
  return settle(Promise.resolve({ error, response }));
}

export async function countersignChallenge(id: string, sha: string): Promise<ActionResult> {
  return settle(
    (await api()).POST("/v1/contracts/{contract_id}/countersign/challenge", {
      params: { path: { contract_id: id } },
      headers: key(),
      body: { document_sha256: sha, viewed_to_end: true },
    }),
  );
}

/** The employer's signature on the exact text (`sha`) with the code sent for `challengeId`. */
export async function countersign(id: string, sha: string, challengeId: string, code: string): Promise<ActionResult> {
  return settle(
    (await api()).POST("/v1/contracts/{contract_id}/countersign", {
      params: { path: { contract_id: id } },
      headers: key(),
      body: { challenge_id: challengeId, code, document_sha256: sha },
    }),
  );
}

/**
 * A bulk send's preview: the full list with every contract's checks, before HR's one explicit
 * confirmation. Nothing is sent yet.
 */
export async function previewBulkSend(_: ActionResult, form: FormData): Promise<ActionResult> {
  return settle(
    (await api()).POST("/v1/contracts/bulk-send", {
      headers: key(form),
      body: {
        contract_ids: list(form, "contract_ids"),
        channels: channels(form),
        signing_deadline: optional(form, "signing_deadline"),
        message: optional(form, "message"),
      },
    }),
  );
}

/** HR confirms exactly the previewed list (its SHA-256); the journeys worker sends it. */
export async function confirmBulkSend(batchId: string, sha: string): Promise<ActionResult> {
  return settle(
    (await api()).POST("/v1/contracts/bulk-send/{batch_id}/confirm", {
      params: { path: { batch_id: batchId } },
      headers: key(),
      body: { preview_sha256: sha },
    }),
  );
}

// --- documents -------------------------------------------------------------------------------------

export async function documentLink(id: string): Promise<ActionResult> {
  const { data, error, response } = await (
    await api()
  ).GET("/v1/documents/{document_id}/view-url", {
    params: { path: { document_id: id } },
  });
  if (data) return { ok: true, data: { url: data.url, watermark: data.watermark } };
  return settle(Promise.resolve({ error, response }));
}

export async function reviewDocument(
  id: string,
  decision: "accept" | "reject",
  reason?: string,
): Promise<ActionResult> {
  return settle(
    (await api()).POST("/v1/documents/{document_id}/review", {
      params: { path: { document_id: id } },
      headers: key(),
      body: { decision, reason: reason || null },
    }),
  );
}

export async function waiveDocument(id: string, reason: string): Promise<ActionResult> {
  return settle(
    (await api()).POST("/v1/documents/{document_id}/waive", {
      params: { path: { document_id: id } },
      headers: key(),
      body: { reason },
    }),
  );
}

// --- tasks, equipment, check-ins -------------------------------------------------------------------

export async function planFirstDay(id: string): Promise<ActionResult> {
  return settle(
    (await api()).POST("/v1/new-hires/{new_hire_id}/agenda", {
      params: { path: { new_hire_id: id } },
      headers: key(),
      body: { preset: "first_day" },
    }),
  );
}

export async function publishAgenda(id: string): Promise<ActionResult> {
  return settle(
    (await api()).POST("/v1/new-hires/{new_hire_id}/agenda/publish", {
      params: { path: { new_hire_id: id } },
      headers: key(),
    }),
  );
}

export async function completeTask(id: string, version: number): Promise<ActionResult> {
  return settle(
    (await api()).PATCH("/v1/tasks/{task_id}", {
      params: { path: { task_id: id } },
      headers: { "If-Match": `"${version}"` },
      body: { status: "done" },
    }),
  );
}

/** The database locks the row, then checks the version rendered in the review. */
export async function reviewTask(
  id: string,
  version: number,
  change: {
    status?: "pending" | "done";
    due_date?: string | null;
    notes?: string | null;
    access_items?: { name: string; done: boolean }[];
  },
): Promise<ActionResult> {
  const result = await settle(
    (await api()).PATCH("/v1/tasks/{task_id}", {
      params: { path: { task_id: id } },
      headers: { "If-Match": `"${version}"` },
      body: {
        status: change.status === "done" || change.status === "pending" ? change.status : undefined,
        due_date: change.due_date,
        notes: change.notes,
        access_items: change.access_items,
      },
    }),
  );
  return result.ok ? { ok: true } : result;
}

/** Resolve ownership on the server. This follow-up cannot trigger a message to a colleague. */
export async function addFollowUp(
  hireId: string,
  title: string,
  due: string,
  requestId: string,
): Promise<ActionResult> {
  const me = await getMe();
  if (!me) return { ok: false };
  const result = await settle(
    (await api()).POST("/v1/new-hires/{new_hire_id}/tasks", {
      params: { path: { new_hire_id: hireId } },
      headers: { "Idempotency-Key": requestId },
      body: {
        title_fa: title.trim(),
        due_date: due,
        owner_role: permissions(me).hr ? "hr" : "manager",
        assignee_user_id: me.id,
        required: false,
      },
    }),
  );
  return result.ok ? { ok: true } : result;
}

export async function addEquipment(hireId: string, _: ActionResult, form: FormData): Promise<ActionResult> {
  return settle(
    (await api()).POST("/v1/new-hires/{new_hire_id}/equipment", {
      params: { path: { new_hire_id: hireId } },
      headers: key(form),
      body: {
        kind: oneOf(text(form, "kind"), EQUIPMENT, "other"),
        description: text(form, "description"),
        serial_no: optional(form, "serial_no"),
      },
    }),
  );
}

export async function handOver(itemId: string): Promise<ActionResult> {
  return settle(
    (await api()).PATCH("/v1/equipment/{item_id}", {
      params: { path: { item_id: itemId } },
      body: { status: "handed_over" },
    }),
  );
}

export async function remindCheckin(id: string): Promise<ActionResult> {
  return settle(
    (await api()).POST("/v1/check-ins/{checkin_id}/remind", { params: { path: { checkin_id: id } }, headers: key() }),
  );
}

// --- probation -------------------------------------------------------------------------------------

export async function saveProbationForm(
  id: string,
  version: number,
  _: ActionResult,
  form: FormData,
): Promise<ActionResult> {
  return settle(
    (await api()).PUT("/v1/probation-reviews/{review_id}/form", {
      params: { path: { review_id: id } },
      headers: { "If-Match": `"${version}"` },
      body: {
        goals: text(form, "goals"),
        progress: text(form, "progress"),
        evidence: text(form, "evidence"),
        strengths: text(form, "strengths"),
        concerns: text(form, "concerns"),
        recommendation: text(form, "recommendation") ? oneOf(text(form, "recommendation"), DECISIONS, "confirm") : null,
      },
    }),
  );
}

export async function decideProbation(
  id: string,
  decision: string,
  note = "",
  extendUntil: string | null = null,
): Promise<ActionResult> {
  const selected = DECISIONS.find((choice) => choice === decision);
  if (!selected || (selected === "extend" && !extendUntil)) return { ok: false, code: "validation-error" };
  return settle(
    (await api()).POST("/v1/probation-reviews/{review_id}/decision", {
      params: { path: { review_id: id } },
      headers: key(),
      body: { decision: selected, note: note || null, extend_until: selected === "extend" ? extendUntil : null },
    }),
  );
}

// --- settings --------------------------------------------------------------------------------------

export async function saveEmployer(_: ActionResult, form: FormData): Promise<ActionResult> {
  const day = insuranceDay(form);
  if (day === undefined) return { ok: false, code: "invalid-insurance-day" };
  return settle(
    (await api()).PUT("/v1/settings/employer", {
      body: {
        legal_name: text(form, "legal_name"),
        national_company_id: text(form, "national_company_id"),
        registration_no: text(form, "registration_no"),
        address: text(form, "address"),
        workplaces: workplaces(form),
        it_user_id: optional(form, "it_user_id"),
        insurance_task_due_day: day,
      },
    }),
  );
}

export async function savePortal(_: ActionResult, form: FormData): Promise<ActionResult> {
  return settle(
    (await api()).PUT("/v1/settings/portal", {
      body: {
        welcome_fa: text(form, "welcome_fa"),
        welcome_en: text(form, "welcome_en"),
        hr_contact: text(form, "hr_contact"),
      },
    }),
  );
}

/** A handbook article for Ask Pazira; the id is a short slug made from the title when new. */
export async function saveArticle(_: ActionResult, form: FormData): Promise<ActionResult> {
  const title = text(form, "title");
  const slug = optional(form, "id") ?? articleSlug(title);
  return settle(
    (await api()).PUT("/v1/knowledge/{article_id}", {
      params: { path: { article_id: slug } },
      body: { title, body: text(form, "body") },
    }),
  );
}

export async function deleteArticle(articleId: string): Promise<ActionResult> {
  return settle((await api()).DELETE("/v1/knowledge/{article_id}", { params: { path: { article_id: articleId } } }));
}
