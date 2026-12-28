# Pazira · AI agents

[Introduction](index.md) · [Features](features.md) · **AI agents** · [Interfaces](interfaces.md) · [Deployment](deployment.md) · [فارسی](../fa/agents.md)

A new colleague starts on Saturday. Import the confirmed hire or enter it once, select the onboarding journey and assign equipment, paperwork and the first check-in to named owners.

<p align="center"><img src="../figures/ai.svg" alt="Request, assistant and review" width="496"></p>

## Try this request

> Find first-week tasks at risk in Pazira. Group them by owner, show dates and leave the contracts and reminders untouched.

Open Copilot and check the active account, product and workspace. Choose a record you can inspect yourself. If several records match, identify the intended one before continuing.

![Pazira](../../images/assistant-guide.png)

## Check first-week tasks

```mermaid
sequenceDiagram
    actor Person
    participant Run as Workflow
    participant P0 as Pazira
    Person->>Run: first_week
    Note over Person,Run: Check account, permissions and inputs
    Run->>P0: get_onboarding_status
    P0-->>Run: Result or request for review
    Run->>P0: get_first_week_plan
    P0-->>Run: Result or request for review
    Run-->>Person: Inspect the record and any outstanding decision
```

The diagram follows the published workflow definition. A free-form model request can choose a different route. Read the inputs and tool order below before starting.

Verify the start date and outstanding documents in the employee view. Publishing a contract template requires two independent legal reviewers on that version. An edit starts a new review.

Use a private copy when editing a contract. Submit a specific revision for legal review. If a reviewer sends it back, edit a new revision and check the review counter before sharing it with a new hire.

## Registered workflows

### Preview onboarding from a template

`onboarding_preview` · `resana.hire_copilot` · Tool sequence

**Inputs** `onboarding_template_id`

1. `pazira.draft_onboarding_plan`

### Check first-week tasks

`first_week` · `resana.hire_copilot` · Tool sequence

**Inputs** `new_hire_id`

1. `pazira.get_onboarding_status`
2. `pazira.get_first_week_plan`

## Access and effects

<p align="center"><img src="../figures/access.svg" alt="Consent, scopes and restrictions" width="496"></p>

The list below describes registered tools. Product installation, consent, delegated scopes and the current role determine what a particular assistant can use. Direct product access and assistant access are checked separately.

`critical` × 1 · `outward` × 9 · `read` × 29 · `write` × 27

For a proposed change, compare the destination, contents, subject and effect with the source. Decline a stale proposal. After approval, open the resulting record in the product. For external actions, check the separate delivery or acceptance receipt.

[Interface and permission inventory](interfaces.md)

## Connect a model in Core

Configure inference on the Core service. Supply the credential through the server's secret manager. Keep it out of the browser, repository, image and logs. Free routes depend on provider capacity and the models currently in its catalogue.

```dotenv
CORE_AI_FREE_MODELS_ONLY=true
CORE_AI_OPENROUTER_DATA_COLLECTION=deny
CORE_AI_TRACE_CONTENT=false
```

For OpenRouter, provide `CORE_AI_OPENROUTER_API_KEY` on the server. Use a synthetic record and inspect the selected route, usage, cost, result and run identifier. A guided workflow may complete entirely through tools. Look for the actual inference receipt to confirm a model call.

## When a run stops

| Symptom | Next check |
| --- | --- |
| Tool unavailable | Check installation, account, scope and consent in that order. |
| Waiting for a decision | Inspect the revision, the eligible reviewer and required votes. |
| Incomplete model response | Keep the original draft. Inspect the finish reason and route capacity. |
| Unknown outcome after retry | Read the run history and target record before submitting another change. |

Watch the journeys worker when scheduled tasks fall behind. Check one hire’s start date, task prerequisites and current template version before replaying a workflow. Replaying a handoff must not create a second hire.

[Introduction](index.md) · [Features](features.md) · **AI agents** · [Interfaces](interfaces.md) · [Deployment](deployment.md)
