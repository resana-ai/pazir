# Pazira · Interfaces

[Introduction](index.md) · [Features](features.md) · [AI agents](agents.md) · **Interfaces** · [Deployment](deployment.md) · [فارسی](../fa/interfaces.md)

A confirmed Kadr hire can enter Pazira through Core. Match the hire reference before creating a manual record. Check the employee portal separately from the HR view.

<p align="center"><img src="../figures/connections.svg" alt="Service handoff and event delivery" width="496"></p>

Use the service base URL and audience-bound token for the target environment. Substitute identifiers from an authorized record. Inspect parameters, request fields and response types in the interactive reference before sending a request.

[Interactive reference](../../../apps/web/public/reference/index.html) · [Connections](../../explore.html?lang=en#connections) · [Filter tools](../../explore.html?lang=en#tools)

## Declared scopes

A dash means the public entry does not assert that flag. Verify effective permissions for the current session.

| Scope | Purpose | Assistant | Staff only |
| --- | --- | --- | --- |
| `pazira.new_hires:read` | See new hires and their onboarding status | Yes | — |
| `pazira.new_hires:write` | Open and update onboarding cases | Yes | — |
| `pazira.templates:read` | See onboarding and contract templates | Yes | — |
| `pazira.templates:write` | Edit templates | — | — |
| `pazira.contracts:read` | See contracts and their checks | Yes | — |
| `pazira.contracts:write` | Send approved contracts for signature | Yes | — |
| `pazira.documents:read` | See which documents are complete | Yes | — |
| `pazira.documents:write` | Request and review documents | Yes | — |
| `pazira.tasks:read` | See onboarding tasks | Yes | — |
| `pazira.tasks:write` | Assign and complete onboarding tasks | Yes | — |
| `pazira.checkins:read` | See check-ins | Yes | — |
| `pazira.checkins:write` | Record check-ins and remind people to answer | Yes | — |
| `pazira.probation:read` | See probation reviews | Yes | — |
| `pazira.probation:write` | Ask for probation decisions | Yes | — |
| `pazira.settings:read` | See settings and the company handbook | Yes | — |
| `pazira.settings:write` | Change settings and write handbook articles | Yes | — |
| `pazira.reports:read` | See reports | Yes | — |
| `pazira.portal:read` | See your onboarding | — | — |
| `pazira.portal:write` | Complete your onboarding | — | — |
| `pazira.ops:read` | See onboarding workflows (Resana operations) | — | Yes |
| `pazira.ops:write` | Repair workflows and legal parameters (Resana operations) | — | Yes |

## MCP tools

<p align="center"><img src="../figures/tools.svg" alt="Workflow, tools and verification" width="496"></p>

Each row names a tool and its declared class. Read the tool policy and approval steps before a change.

| Tool | Class | Activation indicated in the reference |
| --- | --- | --- |
| `pazira.complete_probation_review` | `critical` | No |
| `pazira.ask_details_correction` | `outward` | No |
| `pazira.publish_first_week_plan` | `outward` | No |
| `pazira.remind_check_in` | `outward` | No |
| `pazira.remind_contract_signer` | `outward` | No |
| `pazira.request_document` | `outward` | No |
| `pazira.send_contract_for_signature` | `outward` | No |
| `pazira.set_portal_welcome` | `outward` | No |
| `pazira.update_equipment` | `outward` | No |
| `pazira.update_first_week_item` | `outward` | No |
| `pazira.ask_handbook` | `read` | No |
| `pazira.draft_onboarding_plan` | `read` | No |
| `pazira.get_calendar` | `read` | No |
| `pazira.get_check_in_questions` | `read` | No |
| `pazira.get_contract_history` | `read` | No |
| `pazira.get_first_week_plan` | `read` | No |
| `pazira.get_new_hire_form` | `read` | No |
| `pazira.get_new_hire_team` | `read` | No |
| `pazira.get_new_hire_timeline` | `read` | No |
| `pazira.get_onboarding_report` | `read` | No |
| `pazira.get_onboarding_settings` | `read` | No |
| `pazira.get_onboarding_status` | `read` | No |
| `pazira.get_onboarding_template` | `read` | No |
| `pazira.list_check_ins` | `read` | No |
| `pazira.list_colleagues` | `read` | No |
| `pazira.list_contract_templates` | `read` | No |
| `pazira.list_contracts` | `read` | No |
| `pazira.list_days_off` | `read` | No |
| `pazira.list_document_rules` | `read` | No |
| `pazira.list_documents` | `read` | No |
| `pazira.list_drafts` | `read` | No |
| `pazira.list_equipment` | `read` | No |
| `pazira.list_handbook_articles` | `read` | No |
| `pazira.list_new_hires` | `read` | No |
| `pazira.list_onboarding_tasks` | `read` | No |
| `pazira.list_onboarding_templates` | `read` | No |
| `pazira.list_probation_reviews` | `read` | No |
| `pazira.open_person_step` | `read` | No |
| `pazira.search_records` | `read` | No |
| `pazira.add_check_in_follow_up` | `write` | No |
| `pazira.add_first_week_item` | `write` | No |
| `pazira.add_onboarding_task` | `write` | No |
| `pazira.apply_onboarding_template` | `write` | No |
| `pazira.check_contract` | `write` | No |
| `pazira.complete_onboarding_task` | `write` | No |
| `pazira.copy_onboarding_template` | `write` | No |
| `pazira.create_onboarding_template` | `write` | No |
| `pazira.draft_contract` | `write` | No |
| `pazira.draft_welcome_kit` | `write` | No |
| `pazira.plan_equipment` | `write` | No |
| `pazira.prepare_bulk_contracts` | `write` | No |
| `pazira.restore_new_hire` | `write` | No |
| `pazira.save_handbook_article` | `write` | No |
| `pazira.set_check_in_days` | `write` | No |
| `pazira.set_check_in_questions` | `write` | No |
| `pazira.set_days_off` | `write` | No |
| `pazira.set_document_rules` | `write` | No |
| `pazira.set_new_hire_team` | `write` | No |
| `pazira.set_probation_evaluators` | `write` | No |
| `pazira.set_reminders` | `write` | No |
| `pazira.start_onboarding` | `write` | No |
| `pazira.update_contract_draft` | `write` | No |
| `pazira.update_many_tasks` | `write` | No |
| `pazira.update_new_hire` | `write` | No |
| `pazira.update_onboarding_task` | `write` | No |
| `pazira.update_onboarding_template` | `write` | No |

## Events

| Direction | Published contract names |
| --- | --- |
| Publishes | `pazira.offer.accepted`, `pazira.contract.signed`, `pazira.task.assigned`, `pazira.onboarding.completed`, `pazira.probation.ended`, `pazira.new_hire.rescheduled`, `pazira.new_hire.withdrawn` |
| Consumes | `core.*`, `vaght.booking.created`, `vaght.booking.rescheduled`, `vaght.booking.cancelled` |
| Webhooks | — |

Match the event identifier to the receiving record before replaying a delivery. Confirm the connection separately for this installation.

## HTTP operations

| Method | Path | Operation |
| --- | --- | --- |
| `DELETE` | `/v1/agenda-items/{item_id}` | Remove an item |
| `PATCH` | `/v1/agenda-items/{item_id}` | Change an item (invitations are updated) |
| `GET` | `/v1/base-templates` | Base contract templates and versions for review before use |
| `GET` | `/v1/calendar` | First days, signing deadlines, check-ins, ends of probation and tasks due, by day (HR: the organisation; a manager: their team) |
| `GET` | `/v1/calendar.ics` | The same days as all-day events for a calendar application |
| `GET` | `/v1/check-in-templates/{milestone}` | The questions of a milestone (d30, d60 or d90) |
| `PUT` | `/v1/check-in-templates/{milestone}` | New questions (a new version; past answers keep theirs) |
| `GET` | `/v1/check-ins` | The organisation's check-ins |
| `POST` | `/v1/check-ins/{checkin_id}/follow-up` | A follow-up task from an answer |
| `POST` | `/v1/check-ins/{checkin_id}/remind` | Remind the respondents |
| `POST` | `/v1/check-ins/{checkin_id}/responses` | The manager's own answers |
| `GET` | `/v1/contract-templates` | The organisation's templates and Resana's base ones |
| `POST` | `/v1/contract-templates` | The organisation's own copy of a base template (a draft version) |
| `GET` | `/v1/contract-templates/{template_id}` | A template and its versions |
| `PATCH` | `/v1/contract-templates/{template_id}` | Rename, describe or change where the template applies |
| `POST` | `/v1/contract-templates/{template_id}/rebase` | A fresh draft on the newest base version, with the diff |
| `POST` | `/v1/contract-templates/{template_id}/versions` | A new draft version from the latest one |
| `GET` | `/v1/contracts` | Contracts (filters: status, kind, signing_overdue, version) |
| `POST` | `/v1/contracts/bulk-send` | Preview a bulk send: the full list with validation, before confirming |
| `GET` | `/v1/contracts/bulk-send/{batch_id}` | A bulk send and each contract's result |
| `POST` | `/v1/contracts/bulk-send/{batch_id}/confirm` | Confirm exactly the previewed list once; sending runs in the background |
| `GET` | `/v1/contracts/{contract_id}` | A contract, its text and signers |
| `PATCH` | `/v1/contracts/{contract_id}` | Change variables of a draft (an approved contract returns to draft) |
| `POST` | `/v1/contracts/{contract_id}/approve` | HR approves the final text; the PDF is rendered and hashed |
| `GET` | `/v1/contracts/{contract_id}/audit-trail` | The signing trail (hash-chained) |
| `GET` | `/v1/contracts/{contract_id}/certificate` | A short-lived link to the signature certificate (signing trail page) |
| `GET` | `/v1/contracts/{contract_id}/change-requests` | The new hire's change requests or decline |
| `POST` | `/v1/contracts/{contract_id}/countersign` | The authorised signatory signs (a person, with a valid authority) |
| `POST` | `/v1/contracts/{contract_id}/countersign/challenge` | Ask for the signatory's code (bound to this version) |
| `GET` | `/v1/contracts/{contract_id}/pdf` | A short-lived link to the PDF |
| `POST` | `/v1/contracts/{contract_id}/remind` | Remind whoever has not signed (at most once in 24 hours) |
| `POST` | `/v1/contracts/{contract_id}/send` | Send for signature with a portal invite (same as the MCP tool) |
| `POST` | `/v1/contracts/{contract_id}/validate` | Run the rules again (e.g. after a new year's parameters) |
| `POST` | `/v1/contracts/{contract_id}/void` | Void (or replace with a new version that is signed again) |
| `POST` | `/v1/contracts/{contract_id}/wet-ink` | Record a scanned paper signature, confirmed by HR |
| `DELETE` | `/v1/documents/{document_id}` | Delete a wrong file now, with a reason (it is requested again) |
| `GET` | `/v1/documents/{document_id}` | Metadata, suggested extraction and mismatches (named readers) |
| `POST` | `/v1/documents/{document_id}/download` | A download link, with the reason written to audit |
| `POST` | `/v1/documents/{document_id}/review` | Accept, or ask for a correction with a reason |
| `GET` | `/v1/documents/{document_id}/view-url` | A 60-second watermarked view link (named readers; audited) |
| `POST` | `/v1/documents/{document_id}/waive` | Waive a document, with a reason |
| `GET` | `/v1/drafts` | Drafts waiting for HR (from Kadr, Niroo, Fori or MCP) |
| `DELETE` | `/v1/equipment/{item_id}` | Remove a planned item |
| `PATCH` | `/v1/equipment/{item_id}` | Ready or handed over (the new hire then confirms) |
| `POST` | `/v1/exports` | An asynchronous export (bulk personnel files or a report) |
| `GET` | `/v1/exports/{export_id}` | Export status and a 15-minute link (its creator) |
| `GET` | `/v1/files/{token}` | Download through a signed link (no other credential is needed or accepted) |
| `GET` | `/v1/knowledge` | The company handbook behind Ask Pazira |
| `DELETE` | `/v1/knowledge/{article_id}` | Remove a handbook article |
| `PUT` | `/v1/knowledge/{article_id}` | Write a handbook article |
| `GET` | `/v1/legal-parameters` | This year's and next year's legal parameters (read only, from Core) |
| `GET` | `/v1/letter-templates` | Letter templates (organisation and Resana base) |
| `POST` | `/v1/letter-templates` | The organisation's own letter (a draft that goes through review) |
| `PATCH` | `/v1/letter-templates/{letter_template_id}` | Edit a draft, submit it, approve it (legal) or send it back |
| `GET` | `/v1/me` | The calling user, their organisations and their permissions here |
| `GET` | `/v1/members` | People of the organisation by name, for choosing a manager, a buddy or the IT contact |
| `GET` | `/v1/members/hiring` | Eligible managers and buddies with department and employee code |
| `GET` | `/v1/new-hires` | New hires (a manager sees their own team) |
| `POST` | `/v1/new-hires` | Register a new hire (draft; nothing is sent to anyone) |
| `POST` | `/v1/new-hires/bulk` | Confirm, apply a template, invite or move the start date of several people, with a result for each |
| `POST` | `/v1/new-hires/import` | Import new hires from CSV (dry run first: a row-by-row report) |
| `GET` | `/v1/new-hires/import/{import_id}` | An import's report |
| `DELETE` | `/v1/new-hires/{new_hire_id}` | Delete a draft that was never invited |
| `GET` | `/v1/new-hires/{new_hire_id}` | A new hire |
| `PATCH` | `/v1/new-hires/{new_hire_id}` | Change a manager, buddy or draft details. Use /start-date for an active hire. |
| `GET` | `/v1/new-hires/{new_hire_id}/agenda` | The first-week plan |
| `POST` | `/v1/new-hires/{new_hire_id}/agenda` | Add an item, or the default first day (arrival, team, lunch with the buddy) |
| `GET` | `/v1/new-hires/{new_hire_id}/agenda.ics` | The first-week plan as a calendar |
| `POST` | `/v1/new-hires/{new_hire_id}/agenda/publish` | Show the plan in the portal and send the calendar invitations |
| `POST` | `/v1/new-hires/{new_hire_id}/apply-template` | Apply or swap the onboarding template (preview first) |
| `GET` | `/v1/new-hires/{new_hire_id}/bank-account` | Sheba masked; complete only for a named reader, with a reason |
| `GET` | `/v1/new-hires/{new_hire_id}/check-ins` | Check-ins of a new hire (free text: HR, or the manager if shared) |
| `POST` | `/v1/new-hires/{new_hire_id}/confirm` | Confirm a draft from another product |
| `POST` | `/v1/new-hires/{new_hire_id}/contracts` | A contract from an approved version, prefilled and validated |
| `GET` | `/v1/new-hires/{new_hire_id}/documents` | Status of the requested documents (never their content) |
| `POST` | `/v1/new-hires/{new_hire_id}/documents/request` | Ask again or for an extra document, with a reason |
| `GET` | `/v1/new-hires/{new_hire_id}/equipment` | Equipment of a new hire |
| `POST` | `/v1/new-hires/{new_hire_id}/equipment` | Plan an item (laptop, phone, SIM, access card, uniform…) |
| `GET` | `/v1/new-hires/{new_hire_id}/export` | The personnel file as ZIP (the sensitive part: named readers, with a reason) |
| `POST` | `/v1/new-hires/{new_hire_id}/invite` | Send the portal invite (a person's act) |
| `POST` | `/v1/new-hires/{new_hire_id}/left` | The person left (date and a general reason) |
| `POST` | `/v1/new-hires/{new_hire_id}/offers` | A stand-alone offer (only when it did not come from Kadr) |
| `GET` | `/v1/new-hires/{new_hire_id}/personal-info` | Personal information: masked for HR, complete for named readers |
| `POST` | `/v1/new-hires/{new_hire_id}/personal-info/request-correction` | Ask the new hire to correct some fields |
| `GET` | `/v1/new-hires/{new_hire_id}/readiness` | Day-one readiness and the gaps behind it (no sensitive data) |
| `POST` | `/v1/new-hires/{new_hire_id}/restore` | Undo a withdrawal within 7 days |
| `POST` | `/v1/new-hires/{new_hire_id}/start-date` | Review the first week, then confirm with its digest and If-Match |
| `POST` | `/v1/new-hires/{new_hire_id}/tasks` | An ad-hoc task (HR or the manager) |
| `GET` | `/v1/new-hires/{new_hire_id}/team` | Teammates introduced on the new hire's team page |
| `PUT` | `/v1/new-hires/{new_hire_id}/team` | Choose the teammates to introduce (manager or HR) |
| `GET` | `/v1/new-hires/{new_hire_id}/timeline` | Offer, contract, documents, tasks and check-ins over time |
| `POST` | `/v1/new-hires/{new_hire_id}/welcome-kit` | AI draft of a welcome message and first-week plan (HR reviews it) |
| `POST` | `/v1/new-hires/{new_hire_id}/withdraw` | Withdrawal or no-show, with a reason |
| `GET` | `/v1/offers/{offer_id}` | An offer, exactly as the new hire sees it |
| `PATCH` | `/v1/offers/{offer_id}` | Edit a draft offer |
| `PUT` | `/v1/offers/{offer_id}/document` | Attach the company's own offer PDF |
| `GET` | `/v1/offers/{offer_id}/evidence` | Evidence of acceptance or decline (time, device, IP) |
| `POST` | `/v1/offers/{offer_id}/send` | Send the offer with a portal invite (a person) |
| `POST` | `/v1/offers/{offer_id}/withdraw` | Withdraw a sent offer, with a reason |
| `GET` | `/v1/onboarding-templates` | Onboarding templates |
| `POST` | `/v1/onboarding-templates` | A template: tasks with owner role, gate, working-day offset, dependencies |
| `DELETE` | `/v1/onboarding-templates/{template_id}` | Delete a template nobody uses |
| `GET` | `/v1/onboarding-templates/{template_id}` | A template |
| `PATCH` | `/v1/onboarding-templates/{template_id}` | Edit (applies to future new hires only) |
| `POST` | `/v1/onboarding-templates/{template_id}/duplicate` | Duplicate a template |
| `GET` | `/v1/ops/dsr/{dsr_id}` | How Pazira handled a data subject request |
| `GET` | `/v1/ops/journeys/{new_hire_id}` | Workflow and timers of one new hire (metadata) |
| `POST` | `/v1/ops/journeys/{new_hire_id}/repair` | Re-plan timers and re-create missing tasks, idempotently |
| `GET` | `/v1/ops/legal-parameters/sync` | Reference-pack sync status |
| `PUT` | `/v1/ops/legal-parameters/{year}` | Emergency manual entry until Core's endpoint is ready (two legal approvers) |
| `POST` | `/v1/ops/tenants/{tenant_id}/legal-hold` | Apply or lift a legal hold by legal order (two approvers) |
| `POST` | `/v1/portal/ask` | Ask Pazira: an answer from the company handbook (before consent too) |
| `GET` | `/v1/portal/bank-account` | My Sheba (masked) |
| `PUT` | `/v1/portal/bank-account` | Save my Sheba (IR + 24 digits, mod-97 checked) |
| `GET` | `/v1/portal/check-ins` | My check-ins |
| `POST` | `/v1/portal/check-ins/{checkin_id}` | Answer a check-in (free text: HR only, unless I share it with my manager) |
| `POST` | `/v1/portal/claim` | Link the invite to the signed-in account (same mobile only) |
| `POST` | `/v1/portal/consent` | Consent to processing (recorded as a grant in Core consent) |
| `GET` | `/v1/portal/contract` | The contract to read (RTL, selectable text) and its signers |
| `POST` | `/v1/portal/contract/challenge` | Ask for the signing code (after reading to the end; bound to this version) |
| `POST` | `/v1/portal/contract/change-request` | Ask for a change, or decline, before signing |
| `GET` | `/v1/portal/contract/pdf` | A short-lived link to the contract PDF |
| `POST` | `/v1/portal/contract/separ` | Hand the same PDF to Separ for an independent review (only if Separ is active; nothing about it reaches HR) |
| `POST` | `/v1/portal/contract/sign` | Sign with the code (Persian or Arabic digits are fine) |
| `POST` | `/v1/portal/data-request` | Export my data now, or ask for erasure |
| `GET` | `/v1/portal/documents` | The documents I need to provide, why, and their status |
| `POST` | `/v1/portal/documents` | Start a resumable upload (1 MB chunks; JPG, PNG or PDF up to 10 MB) |
| `POST` | `/v1/portal/documents/{document_id}/confirm-extraction` | Confirm or correct the fields read from my document |
| `GET` | `/v1/portal/equipment` | Items handed over to me |
| `POST` | `/v1/portal/equipment/{item_id}/acknowledge` | Confirm receipt (a code for high-value items) |
| `GET` | `/v1/portal/first-week` | My first week: times, places and people |
| `GET` | `/v1/portal/letters` | Letters I received |
| `GET` | `/v1/portal/me` | Status and the next step |
| `GET` | `/v1/portal/offer` | The offer (visible before consent) |
| `POST` | `/v1/portal/offer/accept` | Accept the offer (evidence: time, device, IP) |
| `POST` | `/v1/portal/offer/decline` | Decline the offer (a reason is optional) |
| `GET` | `/v1/portal/profile` | My personal information and why each field is asked |
| `PUT` | `/v1/portal/profile` | Save my personal information (national id, postal code checked) |
| `GET` | `/v1/portal/tasks` | My own onboarding tasks |
| `PATCH` | `/v1/portal/tasks/{task_id}` | Mark my task done (or reopen it) |
| `GET` | `/v1/portal/team` | My manager, buddy and teammates |
| `PUT` | `/v1/portal/uploads/{upload_id}/chunks/{index}` | Send one chunk (resend safely after a dropped connection) |
| `POST` | `/v1/portal/uploads/{upload_id}/complete` | Assemble, scan and store the file (encrypted) |
| `GET` | `/v1/probation-reviews` | Upcoming and recent reviews (a manager sees their team) |
| `GET` | `/v1/probation-reviews/{review_id}` | A review with the template's legal guidance for each option |
| `PATCH` | `/v1/probation-reviews/{review_id}` | Change the evaluators (HR) |
| `POST` | `/v1/probation-reviews/{review_id}/decision` | The decision — only people in decision_roles, never an agent |
| `PUT` | `/v1/probation-reviews/{review_id}/form` | The manager's evaluation (autosaved with If-Match) |
| `POST` | `/v1/probation-reviews/{review_id}/letter` | Publish a probation letter from the current template to the portal (HR) |
| `GET` | `/v1/reports/{name}` | overview, readiness, tasks, probation (a manager: own team); contracts, documents, check-ins (HR) |
| `GET` | `/v1/saved-hire-views` | My private onboarding views in the current organization |
| `POST` | `/v1/saved-hire-views` | Pin a private set of filters |
| `DELETE` | `/v1/saved-hire-views/{view_id}` | Remove one of my pins |
| `PUT` | `/v1/settings/check-ins` | Check-in schedule and sharing default |
| `GET` | `/v1/settings/documents` | Required documents with their reasons |
| `PUT` | `/v1/settings/documents` | Change requirements (a sensitive one needs a written justification) |
| `PUT` | `/v1/settings/employer` | Employer profile and workplaces |
| `GET` | `/v1/settings/holidays` | Official holidays and the organisation's days off |
| `PUT` | `/v1/settings/holidays` | Replace the organisation's own days off |
| `PUT` | `/v1/settings/portal` | Portal welcome text and HR contact |
| `PUT` | `/v1/settings/probation` | Alert days and who decides |
| `PUT` | `/v1/settings/reminders` | Reminders and escalation |
| `PUT` | `/v1/settings/retention` | Retention within the allowed caps (owner/admin) |
| `GET` | `/v1/settings/sensitive-readers` | Named readers of sensitive documents |
| `PUT` | `/v1/settings/sensitive-readers` | At most three named people (owner/admin; written to audit) |
| `GET` | `/v1/settings/signatories` | Authorised signatories |
| `PUT` | `/v1/settings/signatories` | Replace the signatories (authority and order) |
| `PUT` | `/v1/settings/signing` | Signature methods and deadlines |
| `GET` | `/v1/settings/{section}` | One settings section (employer, signing, reminders, retention, probation, check-ins, portal) |
| `GET` | `/v1/signatures/pending` | Contracts waiting for my signature (signatory) |
| `GET` | `/v1/tasks` | My tasks, or a new hire's (filters: status incl. overdue, due soon) |
| `POST` | `/v1/tasks/bulk` | Complete or reassign several tasks, with a result for each |
| `DELETE` | `/v1/tasks/feed` | Revoke my ICS feed |
| `POST` | `/v1/tasks/feed` | A private ICS feed URL of my due dates (a new one revokes the old) |
| `GET` | `/v1/tasks/feed.ics` | The ICS feed itself (the token in the URL is the key) |
| `GET` | `/v1/tasks/{task_id}` | A task |
| `PATCH` | `/v1/tasks/{task_id}` | Done, reopen, skip (optional tasks; required ones by HR with a reason), reassign or move the due date |
| `GET` | `/v1/template-versions/{version_id}` | Text, variables, rules and guidance |
| `PATCH` | `/v1/template-versions/{version_id}` | Edit a draft version (locked base clauses cannot change) |
| `POST` | `/v1/template-versions/{version_id}/approve` | Legal approval (never by the author of the version) |
| `GET` | `/v1/template-versions/{version_id}/comments` | Clause-by-clause comments |
| `POST` | `/v1/template-versions/{version_id}/comments` | Comment on the version or one clause |
| `GET` | `/v1/template-versions/{version_id}/diff` | Clause-by-clause diff with another version (default: base or previous) |
| `POST` | `/v1/template-versions/{version_id}/preview` | A sample PDF with made-up data and a «نمونه» watermark |
| `POST` | `/v1/template-versions/{version_id}/request-changes` | Send the version back with a comment |
| `POST` | `/v1/template-versions/{version_id}/retire` | No new contracts from this version; existing ones stay valid |
| `POST` | `/v1/template-versions/{version_id}/submit-review` | Send for legal review |
| `GET` | `/v1/webhooks` | Webhook subscriptions to Pazira's public events |
| `POST` | `/v1/webhooks` | Subscribe a URL |
| `DELETE` | `/v1/webhooks/{webhook_id}` | Delete a subscription |
| `GET` | `/v1/webhooks/{webhook_id}` | A subscription |
| `PATCH` | `/v1/webhooks/{webhook_id}` | Change events or URL |
| `GET` | `/v1/webhooks/{webhook_id}/deliveries` | Deliveries and retries |
| `POST` | `/v1/webhooks/{webhook_id}/rotate-secret` | Rotate the signing secret |
| `POST` | `/v1/webhooks/{webhook_id}/test` | Send a test event |

[Introduction](index.md) · [Features](features.md) · [AI agents](agents.md) · **Interfaces** · [Deployment](deployment.md)
