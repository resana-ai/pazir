# Pazira · Features

[Introduction](index.md) · **Features** · [AI agents](agents.md) · [Interfaces](interfaces.md) · [Deployment](deployment.md) · [فارسی](../fa/features.md)

A new colleague starts on Saturday. Import the confirmed hire or enter it once, select the onboarding journey and assign equipment, paperwork and the first check-in to named owners.

<p align="center"><img src="../figures/features.svg" alt="First task, feature index and AI assistant" width="496"></p>

| Guide | Before you start |
| --- | --- |
| [Confirm an accepted hire](features.md#topic-hire-intake) | HR opens Drafts after a connected hiring product records a hire with permission to share details. |
| [Add a new hire](features.md#topic-manual-hire) | HR starts in New hires → New hire with verified contact details and a start date. |
| [Plan around first days and deadlines](features.md#topic-onboarding-calendar) | Open Calendar with access to the new hires you coordinate. Use the month arrows to find the first working week of a new group. |
| [Review a change to the first day](features.md#topic-change-first-day) | In New hires, open an active record you can edit. On Overview, compare the current start date with the one agreed with the new hire. |
| [Preview onboarding with Copilot](features.md#topic-first-week-assistant) | HR opens the dashboard with an organization linked to Resana and access to onboarding templates. |
| [Review first-week blockers](features.md#topic-week-one) | HR or the hire’s manager opens New hires → Person → Tasks with a start date on file. |
| [Record and close a follow-up](features.md#topic-task-follow-up) | HR and managers can add a reminder from a hire’s Tasks tab. Assignees can open individual work from My tasks. |
| [Publish a first-day agenda](features.md#topic-day-one-agenda) | HR or the manager opens the hire’s Tasks tab with permission to write tasks. |
| [Review onboarding documents](features.md#topic-document-review) | Authorized HR reviewers use New hires → Person → Documents. Sensitive material requires the appropriate access. |
| [Prepare and send a contract](features.md#topic-contract-review) | Authorized HR staff use New hires → Person → Contract with employer details and a suitable template version. |
| [Track equipment handover](features.md#topic-equipment) | Authorized staff open the new hire’s Equipment tab when an item is allocated. |
| [Follow up on check-ins](features.md#topic-check-ins) | HR or an authorized manager opens New hires → Person → Check-ins after check-ins have been scheduled. |
| [Review probation](features.md#topic-probation) | Managers and authorized decision-makers open Probation or the review linked from the hire’s record. |
| [Approve a contract template version](features.md#topic-template-votes) | Open the submitted template version. By default, two independent legal reviewers must have both the legal-reviewer relation and permission to edit templates. Exclude the author, submitter and draft editors. |

![Pazira](../../images/workspace.png)

Pazira tracks a new hire, their documents and the owners of onboarding tasks. A document request needs its own review before delivery.

<a id="topic-hire-intake"></a>

## Confirm an accepted hire

<p align="center"><img src="../figures/guide-hire-intake.svg" alt="Confirm an accepted hire" width="496"></p>

HR opens Drafts after a connected hiring product records a hire with permission to share details.

### Steps

1. Check the source, identity, position and first working day.
2. Confirm the draft to prepare onboarding, or discard an incorrect draft after review.

### Worked example

Two incoming Kadr drafts say Arman Mousavi. The accepted offer is for a design lead starting Saturday. The other draft is for a sales role starting Monday.

Verify the identity against the accepted offer and confirm only the design record. Check its generated tasks before deciding when to invite Arman.

### Check the result

The confirmed record appears in New hires with its generated tasks. If permission was withdrawn, resolve it at the hiring source before retrying. Send a portal invitation separately.

> **Field note**
>
> When two drafts show the same name, compare the source position and first day. Confirm only the draft that matches the accepted offer.

### Related API operations and tools

- [`GET /v1/drafts`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=api&item=get+%2Fv1%2Fdrafts)
- [`POST /v1/new-hires/{new_hire_id}/confirm`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=api&item=post+%2Fv1%2Fnew-hires%2F%7Bnew_hire_id%7D%2Fconfirm)
- [`GET /v1/tasks`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=api&item=get+%2Fv1%2Ftasks)
- [`pazira.list_drafts`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=tools&item=read+pazira.list_drafts)
- [`pazira.list_onboarding_tasks`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=tools&item=read+pazira.list_onboarding_tasks)

[Interactive chapter](../../explore.html?lang=en#guide/hire-intake) · [All features](features.md)

<a id="topic-manual-hire"></a>

## Add a new hire

<p align="center"><img src="../figures/guide-manual-hire.svg" alt="Add a new hire" width="496"></p>

HR starts in New hires → New hire with verified contact details and a start date.

### Steps

1. Enter the full name, mobile number, position and first working day.
2. Check the workplace, employment type, manager and buddy.
3. Save and review the new hire’s record.

### Worked example

An external agency hired Maryam as a lab coordinator. HR finds no incoming record, verifies her contact details and enters her first day, manager and workplace.

Search New hires for Maryam. Confirm there is one lab record with the right manager, then review outstanding work before sending her portal invitation.

### Check the result

Use the record to review outstanding requirements. Send the portal invitation only when the information is ready for the new hire.

> **Field note**
>
> Look in incoming hires before adding a person manually. A delayed handoff from Kadr can otherwise leave two records for one start.

### Related API operations and tools

- [`GET /v1/drafts`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=api&item=get+%2Fv1%2Fdrafts)
- [`POST /v1/new-hires`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=api&item=post+%2Fv1%2Fnew-hires)
- [`GET /v1/new-hires/{new_hire_id}/team`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=api&item=get+%2Fv1%2Fnew-hires%2F%7Bnew_hire_id%7D%2Fteam)
- [`pazira.list_new_hires`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=tools&item=read+pazira.list_new_hires)
- [`pazira.get_new_hire_team`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=tools&item=read+pazira.get_new_hire_team)

[Interactive chapter](../../explore.html?lang=en#guide/manual-hire) · [All features](features.md)

<a id="topic-onboarding-calendar"></a>

## Plan around first days and deadlines

<p align="center"><img src="../figures/guide-onboarding-calendar.svg" alt="Plan around first days and deadlines" width="496"></p>

Open Calendar with access to the new hires you coordinate. Use the month arrows to find the first working week of a new group.

### Steps

1. Select First day to find incoming colleagues.
2. Compare those dates with Tasks due, then check Signing deadline, Check-in and End of probation.
3. Open the relevant record to see which task or agreement is still outstanding.

### Worked example

Ava joins on Saturday. Her manager filters the month to first days and due tasks, then checks whether Friday’s equipment handoff leaves someone available to receive the laptop.

Compare the date on Ava’s record with the first-day entry. In the downloaded file, verify the day and the event type before importing it into the team calendar.

### Check the result

Use Add to my calendar to export the selected events as an iCalendar file. Check the month and event types first. Importing the file creates a snapshot in your calendar application.

> **Field note**
>
> Refresh the export after a date change. Importing the same file twice may create duplicate events in your calendar application.

### Related API operations and tools

- [`GET /v1/calendar`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=api&item=get+%2Fv1%2Fcalendar)
- [`GET /v1/calendar.ics`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=api&item=get+%2Fv1%2Fcalendar.ics)
- [`pazira.get_calendar`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=tools&item=read+pazira.get_calendar)

[Interactive chapter](../../explore.html?lang=en#guide/onboarding-calendar) · [All features](features.md)

<a id="topic-change-first-day"></a>

## Review a change to the first day

<p align="center"><img src="../figures/guide-change-first-day.svg" alt="Review a change to the first day" width="496"></p>

In New hires, open an active record you can edit. On Overview, compare the current start date with the one agreed with the new hire.

### Steps

1. Under Move the first day, choose the proposed date or Postpone seven days.
2. Select Review first week.
3. Inspect changes to relative deadlines and reminders, then review fixed appointments, completed tasks and signed terms.

### Worked example

A designer will arrive one week later. Review which equipment deadlines move with the start date and which induction appointments still fall in the original week.

Compare the preview with the saved Overview and Calendar. Completed tasks should stay complete. Follow up on each fixed appointment separately.

### Check the result

Confirm date change only after resolving any conflicts. A signed contract keeps its own date. If someone updated the record after your preview, refresh the record and review the new schedule again.

> **Field note**
>
> An API client first requests a preview. Its confirmation must use the preview digest and the matching record version in If-Match. Review again if either changes.

### Related API operations and tools

- [`GET /v1/new-hires/{new_hire_id}`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=api&item=get+%2Fv1%2Fnew-hires%2F%7Bnew_hire_id%7D)
- [`POST /v1/new-hires/{new_hire_id}/start-date`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=api&item=post+%2Fv1%2Fnew-hires%2F%7Bnew_hire_id%7D%2Fstart-date)
- [`pazira.get_first_week_plan`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=tools&item=read+pazira.get_first_week_plan)
- [`pazira.get_calendar`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=tools&item=read+pazira.get_calendar)

[Interactive chapter](../../explore.html?lang=en#guide/change-first-day) · [All features](features.md)

<a id="topic-first-week-assistant"></a>

## Preview onboarding with Copilot

<p align="center"><img src="../figures/guide-first-week-assistant.svg" alt="Preview onboarding with Copilot" width="496"></p>

HR opens the dashboard with an organization linked to Resana and access to onboarding templates.

### Steps

1. Review the available templates and their tasks.
2. In Copilot, select a template preview or first-week task.
3. Check the selected organization and the requested steps before continuing in Resana.

### Worked example

Nazanin will start remotely. HR previews the engineering onboarding template and notices it assigns a desk collection task to the office manager.

Compare the preview with Nazanin’s tasks. Identify the owner and due date for laptop delivery and account access before changing her plan.

### Check the result

A preview helps compare assignments and due dates. Review the actual hire’s Tasks tab before changing assignments or publishing the agenda.

> **Field note**
>
> A template for an office hire can include a desk handover. For a remote hire, check equipment delivery and account access before confirming the plan.

### Related API operations and tools

- [`GET /v1/onboarding-templates`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=api&item=get+%2Fv1%2Fonboarding-templates)
- [`GET /v1/onboarding-templates/{template_id}`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=api&item=get+%2Fv1%2Fonboarding-templates%2F%7Btemplate_id%7D)
- [`GET /v1/tasks`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=api&item=get+%2Fv1%2Ftasks)
- [`pazira.get_onboarding_template`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=tools&item=read+pazira.get_onboarding_template)
- [`pazira.list_onboarding_tasks`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=tools&item=read+pazira.list_onboarding_tasks)

[Interactive chapter](../../explore.html?lang=en#guide/first-week-assistant) · [All features](features.md)

<a id="topic-week-one"></a>

## Review first-week blockers

<p align="center"><img src="../figures/guide-week-one.svg" alt="Review first-week blockers" width="496"></p>

HR or the hire’s manager opens New hires → Person → Tasks with a start date on file.

### Steps

1. Choose Week one for open tasks due on the first seven calendar days.
2. Compare Today, Overdue and Waiting.
3. Expand a task to see its owner, prerequisite or opening condition.

### Worked example

Kamran starts on Wednesday. His Friday access check falls inside the first week, while a follow-up scheduled for the next Wednesday falls on day eight.

Week one should include the open Friday task and exclude day eight. If the office is closed on Friday, agree a handover date with the assignee.

### Check the result

A waiting task may need an earlier step or a change of stage. An inactive task does not count as overdue. Complete prerequisites before confirming dependent work.

> **Field note**
>
> A start near the weekend still uses calendar days. Check due dates that fall on closed days and agree a workable handoff with the owner.

### Related API operations and tools

- [`GET /v1/tasks`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=api&item=get+%2Fv1%2Ftasks)
- [`GET /v1/tasks/{task_id}`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=api&item=get+%2Fv1%2Ftasks%2F%7Btask_id%7D)
- [`pazira.list_onboarding_tasks`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=tools&item=read+pazira.list_onboarding_tasks)

[Interactive chapter](../../explore.html?lang=en#guide/week-one) · [All features](features.md)

<a id="topic-task-follow-up"></a>

## Record and close a follow-up

<p align="center"><img src="../figures/guide-task-follow-up.svg" alt="Record and close a follow-up" width="496"></p>

HR and managers can add a reminder from a hire’s Tasks tab. Assignees can open individual work from My tasks.

### Steps

1. Choose New follow-up and enter a title and due date.
2. Open the task to check completed access items and record a note.
3. Save changes or confirm completion once the work is done.

### Worked example

Ali creates a reminder for Thursday to check that Hasti can sign in to the support desk. IT has issued her account, but she still cannot sign in.

Ali should find the reminder in My tasks. Leave it open with a note about the failed sign-in and close it only after Hasti verifies access.

### Check the result

The reminder is assigned to its creator. Authorized reviewers can reopen it. If another person saved first, copy your notes, reload and compare the newer version before saving.

> **Field note**
>
> For an account request, confirm the new hire can actually sign in before closing the task. Keep passwords out of follow-up notes.

### Related API operations and tools

- [`POST /v1/new-hires/{new_hire_id}/tasks`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=api&item=post+%2Fv1%2Fnew-hires%2F%7Bnew_hire_id%7D%2Ftasks)
- [`GET /v1/tasks/{task_id}`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=api&item=get+%2Fv1%2Ftasks%2F%7Btask_id%7D)
- [`PATCH /v1/tasks/{task_id}`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=api&item=patch+%2Fv1%2Ftasks%2F%7Btask_id%7D)
- [`pazira.add_onboarding_task`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=tools&item=write+pazira.add_onboarding_task)
- [`pazira.update_onboarding_task`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=tools&item=write+pazira.update_onboarding_task)

[Interactive chapter](../../explore.html?lang=en#guide/task-follow-up) · [All features](features.md)

<a id="topic-day-one-agenda"></a>

## Publish a first-day agenda

<p align="center"><img src="../figures/guide-day-one-agenda.svg" alt="Publish a first-day agenda" width="496"></p>

HR or the manager opens the hire’s Tasks tab with permission to write tasks.

### Steps

1. Under First-week agenda, choose Plan the first day.
2. Review the arrival, team introductions and lunch times.
3. Confirm publication only after checking who should receive invitations.

### Worked example

A Monday start moves to Tuesday. The existing first-day agenda still lists a 9 am welcome and a noon team lunch on Monday.

Move both events to Tuesday and check the recipients before publishing. After publication, verify the Tuesday times in the portal.

### Check the result

Publication exposes the agenda in the portal and requests invitations. For a Vaght scheduling link, copy the event’s external reference from Link to Vaght.

> **Field note**
>
> If the start day changed after planning, compare the date of each meeting with the current hire record before publishing invitations.

### Related API operations and tools

- [`GET /v1/new-hires/{new_hire_id}/agenda`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=api&item=get+%2Fv1%2Fnew-hires%2F%7Bnew_hire_id%7D%2Fagenda)
- [`PATCH /v1/agenda-items/{item_id}`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=api&item=patch+%2Fv1%2Fagenda-items%2F%7Bitem_id%7D)
- [`POST /v1/new-hires/{new_hire_id}/agenda/publish`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=api&item=post+%2Fv1%2Fnew-hires%2F%7Bnew_hire_id%7D%2Fagenda%2Fpublish)
- [`pazira.get_first_week_plan`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=tools&item=read+pazira.get_first_week_plan)
- [`pazira.update_first_week_item`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=tools&item=outward+pazira.update_first_week_item)

[Interactive chapter](../../explore.html?lang=en#guide/day-one-agenda) · [All features](features.md)

<a id="topic-document-review"></a>

## Review onboarding documents

<p align="center"><img src="../figures/guide-document-review.svg" alt="Review onboarding documents" width="496"></p>

Authorized HR reviewers use New hires → Person → Documents. Sensitive material requires the appropriate access.

### Steps

1. Inspect each requirement and its submission status.
2. Open an authorized document and record the reason for access when prompted.
3. Accept it or reject it with a clear correction request.

### Worked example

The second page of a required certificate is cut off. The authorized reviewer opens that submission and requests a replacement showing all four corners of page two.

The certificate should remain unresolved until a readable replacement is reviewed. The correction note should identify the page without repeating its private numbers.

### Check the result

The requirement shows its latest review status. Use a waiver only where your role and policy allow it. Restricted files stay hidden from unauthorized viewers.

> **Field note**
>
> For an unreadable scan, name the affected page and explain what to upload again. Keep sensitive document numbers out of the correction note.

### Related API operations and tools

- [`GET /v1/new-hires/{new_hire_id}/documents`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=api&item=get+%2Fv1%2Fnew-hires%2F%7Bnew_hire_id%7D%2Fdocuments)
- [`GET /v1/documents/{document_id}/view-url`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=api&item=get+%2Fv1%2Fdocuments%2F%7Bdocument_id%7D%2Fview-url)
- [`POST /v1/documents/{document_id}/review`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=api&item=post+%2Fv1%2Fdocuments%2F%7Bdocument_id%7D%2Freview)
- [`pazira.list_documents`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=tools&item=read+pazira.list_documents)

[Interactive chapter](../../explore.html?lang=en#guide/document-review) · [All features](features.md)

<a id="topic-contract-review"></a>

## Prepare and send a contract

<p align="center"><img src="../figures/guide-contract-review.svg" alt="Prepare and send a contract" width="496"></p>

Authorized HR staff use New hires → Person → Contract with employer details and a suitable template version.

### Steps

1. Select the template version and enter the monthly wage.
2. Review the term, validation messages and generated PDF.
3. Obtain the required approval before sending for signature.

### Worked example

The employment letter for Nima specifies a six-month term. The draft PDF was generated from a version with a different end date.

Pause signature collection. Confirm the approved template version and end date, run validation and read the corrected PDF before seeking the required approval.

### Check the result

The record shows signature progress and the applicable deadline. Correct validation issues before sending or use a reminder for a pending signature.

> **Field note**
>
> When the template changes, check the version on the PDF. Route the revised template to eligible independent reviewers before using it again.

### Related API operations and tools

- [`GET /v1/contracts/{contract_id}`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=api&item=get+%2Fv1%2Fcontracts%2F%7Bcontract_id%7D)
- [`POST /v1/contracts/{contract_id}/validate`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=api&item=post+%2Fv1%2Fcontracts%2F%7Bcontract_id%7D%2Fvalidate)
- [`GET /v1/contracts/{contract_id}/pdf`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=api&item=get+%2Fv1%2Fcontracts%2F%7Bcontract_id%7D%2Fpdf)
- [`pazira.list_contract_templates`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=tools&item=read+pazira.list_contract_templates)
- [`pazira.check_contract`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=tools&item=write+pazira.check_contract)

[Interactive chapter](../../explore.html?lang=en#guide/contract-review) · [All features](features.md)

<a id="topic-equipment"></a>

## Track equipment handover

<p align="center"><img src="../figures/guide-equipment.svg" alt="Track equipment handover" width="496"></p>

Authorized staff open the new hire’s Equipment tab when an item is allocated.

### Steps

1. Add the equipment type, description and serial number.
2. Verify the physical item with the recipient, then record the handover.

### Worked example

Two identical laptops arrive for Aida and Milad. Aida’s allocation lists serial L204, but the device at her desk reads L240.

Match the device to the correct allocation before recording handover. Afterward, check whether Aida has acknowledged receipt as well.

### Check the result

The item’s status changes after handover. Check the acknowledgment separately before treating the receipt as confirmed.

> **Field note**
>
> Match the serial on the device to the handover entry. Two identical laptop models can still belong to different recipients.

### Related API operations and tools

- [`GET /v1/new-hires/{new_hire_id}/equipment`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=api&item=get+%2Fv1%2Fnew-hires%2F%7Bnew_hire_id%7D%2Fequipment)
- [`PATCH /v1/equipment/{item_id}`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=api&item=patch+%2Fv1%2Fequipment%2F%7Bitem_id%7D)
- [`pazira.list_equipment`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=tools&item=read+pazira.list_equipment)
- [`pazira.update_equipment`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=tools&item=outward+pazira.update_equipment)

[Interactive chapter](../../explore.html?lang=en#guide/equipment) · [All features](features.md)

<a id="topic-check-ins"></a>

## Follow up on check-ins

<p align="center"><img src="../figures/guide-check-ins.svg" alt="Follow up on check-ins" width="496"></p>

HR or an authorized manager opens New hires → Person → Check-ins after check-ins have been scheduled.

### Steps

1. Review the milestone, respondent and response status.
2. For a pending check-in, verify the recipient and use the reminder action when it is available.

### Worked example

On day 30, Reza’s response is complete. His manager’s check-in for the same milestone is still waiting.

If a reminder is available, address it only to the manager. The manager’s status should stay pending until a response is recorded.

### Check the result

A reminder asks for a response. Revisit the record to see whether the respondent has answered before taking further action.

> **Field note**
>
> A milestone can have separate responses from the manager and employee. Look for the missing respondent before sending a reminder.

### Related API operations and tools

- [`GET /v1/new-hires/{new_hire_id}/check-ins`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=api&item=get+%2Fv1%2Fnew-hires%2F%7Bnew_hire_id%7D%2Fcheck-ins)
- [`POST /v1/check-ins/{checkin_id}/remind`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=api&item=post+%2Fv1%2Fcheck-ins%2F%7Bcheckin_id%7D%2Fremind)
- [`pazira.list_check_ins`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=tools&item=read+pazira.list_check_ins)
- [`pazira.remind_check_in`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=tools&item=outward+pazira.remind_check_in)

[Interactive chapter](../../explore.html?lang=en#guide/check-ins) · [All features](features.md)

<a id="topic-probation"></a>

## Review probation

<p align="center"><img src="../figures/guide-probation.svg" alt="Review probation" width="496"></p>

Managers and authorized decision-makers open Probation or the review linked from the hire’s record.

### Steps

1. Review the due date and required roles.
2. Enter the manager’s assessment and recommendation, then inspect the recorded votes.
3. The authorized person selects the final outcome.

### Worked example

The sales manager recommends retaining Zahra at the end of probation. This review requires decisions from both the manager and HR, and only the manager has voted.

Check which role is missing. Keep the case open for HR and verify the recorded final outcome after the required human decisions.

### Check the result

The system records a human decision. If a review is incomplete, return to the missing assessment or required role before deciding.

> **Field note**
>
> A recommendation can be recorded while a required vote is missing. Check which roles have responded before recording the final outcome.

### Related API operations and tools

- [`GET /v1/probation-reviews/{review_id}`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=api&item=get+%2Fv1%2Fprobation-reviews%2F%7Breview_id%7D)
- [`PUT /v1/probation-reviews/{review_id}/form`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=api&item=put+%2Fv1%2Fprobation-reviews%2F%7Breview_id%7D%2Fform)
- [`POST /v1/probation-reviews/{review_id}/decision`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=api&item=post+%2Fv1%2Fprobation-reviews%2F%7Breview_id%7D%2Fdecision)
- [`pazira.list_probation_reviews`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=tools&item=read+pazira.list_probation_reviews)

[Interactive chapter](../../explore.html?lang=en#guide/probation) · [All features](features.md)

<a id="topic-template-votes"></a>

## Approve a contract template version

<p align="center"><img src="../figures/guide-template-votes.svg" alt="Approve a contract template version" width="496"></p>

Open the submitted template version. By default, two independent legal reviewers must have both the legal-reviewer relation and permission to edit templates. Exclude the author, submitter and draft editors.

### Steps

1. Read the full text and the submitted version.
2. Approve it or return it with the reason for a change.
3. Check the count after the first approval.
4. The second eligible reviewer must open and approve that version separately.

### Worked example

Saba edited and submitted template version four. Two eligible legal reviewers, Roya and Mehran, were uninvolved in editing it. Roya approves and Mehran spots an incorrect clause.

One approval leaves the version pending. Mehran should return it with the clause number. After correction and resubmission the count starts again at zero, and Saba remains ineligible.

### Check the result

A correction sends the draft back and clears the votes. Submit the corrected version for review again. An older submission keeps its original reviewer count. An approved template still requires the actual contract to be checked before sending.

> **Field note**
>
> An eligible reviewer who edited the draft cannot cast one of the two votes. Ask another authorized legal reviewer to open the submitted version.

### Related API operations and tools

- [`GET /v1/template-versions/{version_id}`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=api&item=get+%2Fv1%2Ftemplate-versions%2F%7Bversion_id%7D)
- [`POST /v1/template-versions/{version_id}/approve`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=api&item=post+%2Fv1%2Ftemplate-versions%2F%7Bversion_id%7D%2Fapprove)
- [`POST /v1/template-versions/{version_id}/request-changes`](../../../apps/web/public/reference/index.html?lang=en&product=pazira&section=api&item=post+%2Fv1%2Ftemplate-versions%2F%7Bversion_id%7D%2Frequest-changes)

[Interactive chapter](../../explore.html?lang=en#guide/template-votes) · [All features](features.md)

[Introduction](index.md) · **Features** · [AI agents](agents.md) · [Interfaces](interfaces.md) · [Deployment](deployment.md)
