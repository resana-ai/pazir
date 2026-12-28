# What an assistant can do in Pazira

Written by `python scripts/agent_actions.py` from `apps/api/src/pazira_api/mcp`. A test compares it with the API's routes, so a new action needs a tool or a reason.

Classes: `read` looks. `write` changes something inside the company. `outward` reaches another person or changes what they see, and waits for a person's yes in Resana. `critical` is a person's own decision: the tool only returns the page.

Tools: 66.

## Tools

| Tool | Class | What it does |
| --- | --- | --- |
| `add_check_in_follow_up` | write | Turn a check-in into a follow-up task for HR, the manager or the buddy, with a due date. |
| `add_first_week_item` | write | Add an item to one new hire's first-week plan: a start time, a title, a place or a meeting link and the colleagues who join. |
| `add_onboarding_task` | write | Add a task to one new hire's onboarding. |
| `apply_onboarding_template` | write | Give a new hire the tasks of another onboarding template. |
| `ask_details_correction` | outward | Ask a new hire to correct some of the personal details they entered, with a message they will read. |
| `ask_handbook` | read | Ask Pazira: answers a question from the company handbook HR keeps in Pazira (policies, first day, parking, equipment, leave) with its sources, in Persian or English. |
| `check_contract` | write | Check a contract draft against its template's rules again. |
| `complete_onboarding_task` | write | Mark a task assigned to the user as done, with an optional note. |
| `complete_probation_review` | critical | Record the end-of-probation decision. |
| `copy_onboarding_template` | write | Copy an onboarding template under a new name, to change the copy and keep the original. |
| `create_onboarding_template` | write | Create an onboarding template: its name, whom it is for and its tasks with owner and day. |
| `draft_contract` | write | Prepare a contract for a new hire from an approved template version. |
| `draft_onboarding_plan` | read | Preview a company's onboarding template without creating a hire or assigning tasks. |
| `draft_welcome_kit` | write | Draft a welcome message, a focus for each day of the first week and tips for the buddy. |
| `get_calendar` | read | What happens on which day between from_date and to_date (YYYY-MM-DD, at most 62 days; by default the next 14 days): first days with their readiness, contract signing deadlines, check-ins that open or close, ends of probation and how many tasks fall due. |
| `get_check_in_questions` | read | The questions a new hire and their manager get at day 30, 60 or 90. |
| `get_contract_history` | read | The steps of one contract with their dates: created, approved, sent, viewed, signed, and whether the signing record is unbroken. |
| `get_first_week_plan` | read | The first-week plan of one new hire: each item's time, title, place and the colleagues in it, and whether the plan is already published to the portal. |
| `get_new_hire_form` | read | What a new hire entered in their own portal, shaped for an HR or insurance form: name, father's name, role, start date, and the contact, identity, address and bank fields. |
| `get_new_hire_team` | read | The colleagues a new hire is introduced to, with their role and introduction. |
| `get_new_hire_timeline` | read | What happened with one new hire so far and when: invited, offer answered, contract sent and signed, started. |
| `get_onboarding_report` | read | One of Pazira's reports. |
| `get_onboarding_settings` | read | The current reminders, check-in days, probation alerts or portal welcome text. |
| `get_onboarding_status` | read | Status of offer, contract, documents (complete/missing only), tasks and probation dates for one new hire or those starting soon. |
| `get_onboarding_template` | read | One onboarding template with its tasks, who owns them and on which day they are due. |
| `list_check_ins` | read | The 30, 60 and 90 day check-ins: who was asked (the new hire or the manager), when it opened and closes and whether it was answered. |
| `list_colleagues` | read | The people of the company with their user id, name and role. |
| `list_contract_templates` | read | The company's contract templates and Resana's base ones, with the id of every version. |
| `list_contracts` | read | Contracts with their status (draft, approved, sent, employee_signed, completed, declined, void), dates and signing deadline; ready_to_send marks the ones send_contract_for_signature accepts. |
| `list_days_off` | read | Official holidays and the company's own days off that due dates are planned around. |
| `list_document_rules` | read | The documents every new hire is asked for, for which contracts, and why. |
| `list_documents` | read | The documents one new hire was asked for and where each stands (requested, uploaded, accepted, rejected, waived), with the reason of a rejection. |
| `list_drafts` | read | New hires another product or an agent created that still wait for HR to confirm them: who, the job, the start date and source. |
| `list_equipment` | read | The equipment planned for one new hire (laptop, phone, SIM, access card, uniform) and where each item stands: planned, ready, handed over, and whether the new hire confirmed receiving it. |
| `list_handbook_articles` | read | The articles of the company handbook that ask_handbook answers from: id, title, length and when each was last changed. |
| `list_new_hires` | read | Find new hires by name, role or department. |
| `list_onboarding_tasks` | read | Onboarding tasks of the user (IT, manager, buddy) or of one new hire. |
| `list_onboarding_templates` | read | The company's onboarding templates with the id start_onboarding takes, who each applies to and how many tasks it creates. |
| `list_probation_reviews` | read | Probation reviews coming up or recently decided, with the review id complete_probation_review takes, the due date and the status. |
| `open_person_step` | read | The page for a step only a person takes: confirm a draft, invite a new hire, send or withdraw an offer, withdraw someone, record leaving, review documents, approve, send, sign or void a contract, name signatories, delete something. |
| `plan_equipment` | write | Plan a piece of equipment for one new hire. |
| `prepare_bulk_contracts` | write | Prepare several approved contracts to be sent together and check each one. |
| `publish_first_week_plan` | outward | Show the first-week plan to the new hire in the portal and send the calendar invitations to the colleagues in it. |
| `remind_check_in` | outward | Send a reminder to the people who have not answered an open check-in. |
| `remind_contract_signer` | outward | Remind whoever has to sign a sent contract next, the new hire or the company's signatory. |
| `request_document` | outward | Ask the new hire for a document again (after a rejection or a waiver) or for an extra one, with the reason they will read. |
| `restore_new_hire` | write | Bring back a new hire who was withdrawn in the last 7 days. |
| `save_handbook_article` | write | Write or replace an article of the company handbook that Ask Pazira answers new hires from. |
| `search_records` | read | Search onboarding roles visible to this caller. |
| `send_contract_for_signature` | outward | Send an HR-approved contract to the new hire for signature, with a portal invite. |
| `set_check_in_days` | write | Choose which of the day 30, 60 and 90 check-ins new hires get, and whether answers are shared with the manager by default. |
| `set_check_in_questions` | write | Replace the questions of the day 30, 60 or 90 check-in for the new hire or the manager. |
| `set_days_off` | write | Replace the company's own days off. |
| `set_document_rules` | write | Change which documents new hires are asked for and the reason they read. |
| `set_new_hire_team` | write | Replace the list of colleagues a new hire is introduced to. |
| `set_portal_welcome` | outward | Replace the welcome text and HR contact every new hire sees in their portal. |
| `set_probation_evaluators` | write | Choose which colleagues give their view in a probation review, up to five user ids. |
| `set_reminders` | write | Set on which days tasks and missing documents are reminded, by which channels and the quiet hours. |
| `start_onboarding` | write | Create a draft new hire and onboarding plan from the matching template for a hire recorded elsewhere. |
| `update_contract_draft` | write | Change values, the way of signing or the signatory of a contract that is still a draft. |
| `update_equipment` | outward | Mark a new hire's laptop, phone or other item as ready or handed over, or correct its description. |
| `update_first_week_item` | outward | Change the time, place, title or people of an item in a new hire's first week. |
| `update_many_tasks` | write | Finish several onboarding tasks or hand them to one colleague in one step. |
| `update_new_hire` | write | Change a new hire's start date, manager, buddy, department, workplace or job title. |
| `update_onboarding_task` | write | Hand a task to another colleague, move its due date or add a note. |
| `update_onboarding_template` | write | Change an onboarding template's name, audience or tasks. |

## Actions of the pages

| Address | Tool | Class |
| --- | --- | --- |
| `PATCH /agenda-items/{item_id}` | `update_first_week_item` | outward |
| `GET /calendar` | `get_calendar` | read |
| `GET /check-in-templates/{milestone}` | `get_check_in_questions` | read |
| `PUT /check-in-templates/{milestone}` | `set_check_in_questions` | write |
| `GET /check-ins` | `list_check_ins` | read |
| `POST /check-ins/{checkin_id}/follow-up` | `add_check_in_follow_up` | write |
| `POST /check-ins/{checkin_id}/remind` | `remind_check_in` | outward |
| `GET /contract-templates` | `list_contract_templates` | read |
| `GET /contracts` | `list_contracts` | read |
| `POST /contracts/bulk-send` | `prepare_bulk_contracts` | write |
| `GET /contracts/{contract_id}` | `list_contracts` | read |
| `PATCH /contracts/{contract_id}` | `update_contract_draft` | write |
| `POST /contracts/{contract_id}/approve` | `open_person_step` | read |
| `GET /contracts/{contract_id}/audit-trail` | `get_contract_history` | read |
| `POST /contracts/{contract_id}/countersign` | `open_person_step` | read |
| `POST /contracts/{contract_id}/countersign/challenge` | `open_person_step` | read |
| `POST /contracts/{contract_id}/remind` | `remind_contract_signer` | outward |
| `POST /contracts/{contract_id}/send` | `send_contract_for_signature` | outward |
| `POST /contracts/{contract_id}/validate` | `check_contract` | write |
| `POST /contracts/{contract_id}/void` | `open_person_step` | read |
| `POST /contracts/{contract_id}/wet-ink` | `open_person_step` | read |
| `POST /documents/{document_id}/review` | `open_person_step` | read |
| `POST /documents/{document_id}/waive` | `open_person_step` | read |
| `GET /drafts` | `list_drafts` | read |
| `DELETE /equipment/{item_id}` | `open_person_step` | read |
| `PATCH /equipment/{item_id}` | `update_equipment` | outward |
| `GET /knowledge` | `list_handbook_articles` | read |
| `DELETE /knowledge/{article_id}` | `open_person_step` | read |
| `PUT /knowledge/{article_id}` | `save_handbook_article` | write |
| `GET /members` | `list_colleagues` | read |
| `GET /new-hires` | `list_new_hires` | read |
| `POST /new-hires` | `start_onboarding` | write |
| `GET /new-hires/{new_hire_id}` | `get_onboarding_status` | read |
| `PATCH /new-hires/{new_hire_id}` | `update_new_hire` | write |
| `GET /new-hires/{new_hire_id}/agenda` | `get_first_week_plan` | read |
| `POST /new-hires/{new_hire_id}/agenda` | `add_first_week_item` | write |
| `POST /new-hires/{new_hire_id}/agenda/publish` | `publish_first_week_plan` | outward |
| `POST /new-hires/{new_hire_id}/apply-template` | `apply_onboarding_template` | write |
| `GET /new-hires/{new_hire_id}/bank-account` | `get_new_hire_form` | read |
| `GET /new-hires/{new_hire_id}/check-ins` | `list_check_ins` | read |
| `POST /new-hires/{new_hire_id}/confirm` | `open_person_step` | read |
| `POST /new-hires/{new_hire_id}/contracts` | `draft_contract` | write |
| `GET /new-hires/{new_hire_id}/documents` | `list_documents` | read |
| `POST /new-hires/{new_hire_id}/documents/request` | `request_document` | outward |
| `GET /new-hires/{new_hire_id}/equipment` | `list_equipment` | read |
| `POST /new-hires/{new_hire_id}/equipment` | `plan_equipment` | write |
| `POST /new-hires/{new_hire_id}/invite` | `open_person_step` | read |
| `POST /new-hires/{new_hire_id}/left` | `open_person_step` | read |
| `POST /new-hires/{new_hire_id}/offers` | `open_person_step` | read |
| `GET /new-hires/{new_hire_id}/personal-info` | `get_new_hire_form` | read |
| `POST /new-hires/{new_hire_id}/personal-info/request-correction` | `ask_details_correction` | outward |
| `GET /new-hires/{new_hire_id}/readiness` | `get_onboarding_status` | read |
| `POST /new-hires/{new_hire_id}/restore` | `restore_new_hire` | write |
| `POST /new-hires/{new_hire_id}/tasks` | `add_onboarding_task` | write |
| `GET /new-hires/{new_hire_id}/team` | `get_new_hire_team` | read |
| `PUT /new-hires/{new_hire_id}/team` | `set_new_hire_team` | write |
| `GET /new-hires/{new_hire_id}/timeline` | `get_new_hire_timeline` | read |
| `POST /new-hires/{new_hire_id}/welcome-kit` | `draft_welcome_kit` | write |
| `POST /new-hires/{new_hire_id}/withdraw` | `open_person_step` | read |
| `PATCH /offers/{offer_id}` | `open_person_step` | read |
| `POST /offers/{offer_id}/send` | `open_person_step` | read |
| `POST /offers/{offer_id}/withdraw` | `open_person_step` | read |
| `GET /onboarding-templates` | `list_onboarding_templates` | read |
| `POST /onboarding-templates` | `create_onboarding_template` | write |
| `DELETE /onboarding-templates/{template_id}` | `open_person_step` | read |
| `GET /onboarding-templates/{template_id}` | `get_onboarding_template` | read |
| `PATCH /onboarding-templates/{template_id}` | `update_onboarding_template` | write |
| `POST /onboarding-templates/{template_id}/duplicate` | `copy_onboarding_template` | write |
| `GET /probation-reviews` | `list_probation_reviews` | read |
| `PATCH /probation-reviews/{review_id}` | `set_probation_evaluators` | write |
| `POST /probation-reviews/{review_id}/decision` | `complete_probation_review` | critical |
| `GET /reports/{name}` | `get_onboarding_report` | read |
| `PUT /settings/check-ins` | `set_check_in_days` | write |
| `GET /settings/documents` | `list_document_rules` | read |
| `PUT /settings/documents` | `set_document_rules` | write |
| `PUT /settings/employer` | `open_person_step` | read |
| `GET /settings/holidays` | `list_days_off` | read |
| `PUT /settings/holidays` | `set_days_off` | write |
| `PUT /settings/portal` | `set_portal_welcome` | outward |
| `PUT /settings/reminders` | `set_reminders` | write |
| `PUT /settings/sensitive-readers` | `open_person_step` | read |
| `PUT /settings/signatories` | `open_person_step` | read |
| `GET /settings/{section}` | `get_onboarding_settings` | read |
| `GET /tasks` | `list_onboarding_tasks` | read |
| `POST /tasks/bulk` | `update_many_tasks` | write |
| `GET /tasks/{task_id}` | `list_onboarding_tasks` | read |
| `PATCH /tasks/{task_id}` | `update_onboarding_task` | write |

## Without a tool

| Address | Reason |
| --- | --- |
| `DELETE /agenda-items/{item_id}` | Deleting is done on the new hire's page. |
| `GET /base-templates` | Part of `list_contract_templates`. |
| `GET /calendar.ics` | Raw file bytes or a link to them: a tool never carries them. |
| `POST /check-ins/{checkin_id}/responses` | A person answers their own check-in. |
| `POST /contract-templates` | It needs the right to change contract templates (`pazira.templates:write`), which Resana's agents do not hold; asked for in the access list. |
| `GET /contract-templates/{template_id}` | Part of `list_contract_templates`. |
| `PATCH /contract-templates/{template_id}` | It needs the right to change contract templates (`pazira.templates:write`), which Resana's agents do not hold; asked for in the access list. |
| `POST /contract-templates/{template_id}/rebase` | It needs the right to change contract templates (`pazira.templates:write`), which Resana's agents do not hold; asked for in the access list. |
| `POST /contract-templates/{template_id}/versions` | It needs the right to change contract templates (`pazira.templates:write`), which Resana's agents do not hold; asked for in the access list. |
| `GET /contracts/bulk-send/{batch_id}` | The bulk page shows it while a person confirms. |
| `POST /contracts/bulk-send/{batch_id}/confirm` | Only a person sends many contracts at once. |
| `GET /contracts/{contract_id}/certificate` | Raw file bytes or a link to them: a tool never carries them. |
| `GET /contracts/{contract_id}/change-requests` | What a new hire or a manager wrote in confidence; it stays on the page. |
| `GET /contracts/{contract_id}/pdf` | Raw file bytes or a link to them: a tool never carries them. |
| `DELETE /documents/{document_id}` | Sensitive records: only a person sees or removes them, on the page. |
| `GET /documents/{document_id}` | Sensitive records: only a person sees or removes them, on the page. |
| `POST /documents/{document_id}/download` | Sensitive records: only a person sees or removes them, on the page. |
| `GET /documents/{document_id}/view-url` | Sensitive records: only a person sees or removes them, on the page. |
| `POST /exports` | Raw file bytes or a link to them: a tool never carries them. |
| `GET /exports/{export_id}` | Raw file bytes or a link to them: a tool never carries them. |
| `GET /files/{token}` | Raw file bytes or a link to them: a tool never carries them. |
| `GET /legal-parameters` | The text of a contract or letter is read and compared by a person on the page. |
| `GET /letter-templates` | The text of a contract or letter is read and compared by a person on the page. |
| `POST /letter-templates` | It needs the right to change contract templates (`pazira.templates:write`), which Resana's agents do not hold; asked for in the access list. |
| `PATCH /letter-templates/{letter_template_id}` | It needs the right to change contract templates (`pazira.templates:write`), which Resana's agents do not hold; asked for in the access list. |
| `GET /me` | The signed-in person; every call already carries who it is for. |
| `GET /members/hiring` | Only a human HR user can see the employee codes in this picker. |
| `POST /new-hires/bulk` | Only a person does it for many people; each step has its own tool. |
| `POST /new-hires/import` | Raw file bytes or a link to them: a tool never carries them. |
| `GET /new-hires/import/{import_id}` | Raw file bytes or a link to them: a tool never carries them. |
| `DELETE /new-hires/{new_hire_id}` | Deleting a person's record is done on the page. |
| `GET /new-hires/{new_hire_id}/agenda.ics` | Raw file bytes or a link to them: a tool never carries them. |
| `GET /new-hires/{new_hire_id}/export` | Raw file bytes or a link to them: a tool never carries them. |
| `POST /new-hires/{new_hire_id}/start-date` | HR must review bookings and signatures. |
| `GET /offers/{offer_id}` | It shows pay; `get_onboarding_status` says where the offer stands. |
| `PUT /offers/{offer_id}/document` | Raw file bytes or a link to them: a tool never carries them. |
| `GET /offers/{offer_id}/evidence` | It shows where and how a person answered an offer. |
| `GET /probation-reviews/{review_id}` | What a new hire or a manager wrote in confidence; it stays on the page. |
| `PUT /probation-reviews/{review_id}/form` | What a new hire or a manager wrote in confidence; it stays on the page. |
| `POST /probation-reviews/{review_id}/letter` | The people who decided issue the letter. |
| `GET /saved-hire-views` | Private filter names and queries belong to the signed-in person. Only they can use their pinned views. |
| `POST /saved-hire-views` | Private filter names and queries belong to the signed-in person. Only they can use their pinned views. |
| `DELETE /saved-hire-views/{view_id}` | Private filter names and queries belong to the signed-in person. Only they can use their pinned views. |
| `PUT /settings/probation` | It says who decides about probation; changed on the page. |
| `PUT /settings/retention` | A setting about privacy or signing; a person changes it on the settings page. |
| `GET /settings/sensitive-readers` | Sensitive records: only a person sees or removes them, on the page. |
| `GET /settings/signatories` | A setting about privacy or signing; a person changes it on the settings page. |
| `PUT /settings/signing` | A setting about privacy or signing; a person changes it on the settings page. |
| `GET /signatures/pending` | Only the signatory sees what waits for their own signature. |
| `DELETE /tasks/feed` | A secret calendar address for the person's own calendar app. |
| `POST /tasks/feed` | A secret calendar address for the person's own calendar app. |
| `GET /tasks/feed.ics` | A secret calendar address for the person's own calendar app. |
| `GET /template-versions/{version_id}` | The text of a contract or letter is read and compared by a person on the page. |
| `PATCH /template-versions/{version_id}` | It needs the right to change contract templates (`pazira.templates:write`), which Resana's agents do not hold; asked for in the access list. |
| `POST /template-versions/{version_id}/approve` | A lawyer of the company decides it. |
| `GET /template-versions/{version_id}/comments` | The text of a contract or letter is read and compared by a person on the page. |
| `POST /template-versions/{version_id}/comments` | It needs the right to change contract templates (`pazira.templates:write`), which Resana's agents do not hold; asked for in the access list. |
| `GET /template-versions/{version_id}/diff` | The text of a contract or letter is read and compared by a person on the page. |
| `POST /template-versions/{version_id}/preview` | Raw file bytes or a link to them: a tool never carries them. |
| `POST /template-versions/{version_id}/request-changes` | A lawyer of the company decides it. |
| `POST /template-versions/{version_id}/retire` | A lawyer of the company decides it. |
| `POST /template-versions/{version_id}/submit-review` | It needs the right to change contract templates (`pazira.templates:write`), which Resana's agents do not hold; asked for in the access list. |
| `GET /webhooks` | Developer settings with an address or a secret. |
| `POST /webhooks` | Developer settings with an address or a secret. |
| `DELETE /webhooks/{webhook_id}` | Developer settings with an address or a secret. |
| `GET /webhooks/{webhook_id}` | Developer settings with an address or a secret. |
| `PATCH /webhooks/{webhook_id}` | Developer settings with an address or a secret. |
| `GET /webhooks/{webhook_id}/deliveries` | Developer settings with an address or a secret. |
| `POST /webhooks/{webhook_id}/rotate-secret` | Developer settings with an address or a secret. |
| `POST /webhooks/{webhook_id}/test` | Developer settings with an address or a secret. |
