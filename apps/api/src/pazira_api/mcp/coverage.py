"""Which tool does each action of the pages, or why none does; ``docs/agent-actions.md`` is written
from here and a test compares it with the API's routes."""

from pazira_api.mcp.catalog import ACTIONS
from pazira_api.mcp.tools import CATALOG

STEP = "open_person_step"
OTHER_TOOLS = {
    "GET /calendar": "get_calendar",
    "GET /new-hires": "list_new_hires",
    "POST /new-hires": "start_onboarding",
    "GET /new-hires/{new_hire_id}": "get_onboarding_status",
    "GET /new-hires/{new_hire_id}/readiness": "get_onboarding_status",
    "GET /drafts": "list_drafts",
    "GET /contracts": "list_contracts",
    "GET /contracts/{contract_id}": "list_contracts",
    "POST /contracts/{contract_id}/send": "send_contract_for_signature",
    "GET /new-hires/{new_hire_id}/documents": "list_documents",
    "POST /new-hires/{new_hire_id}/documents/request": "request_document",
    "GET /new-hires/{new_hire_id}/personal-info": "get_new_hire_form",
    "GET /new-hires/{new_hire_id}/bank-account": "get_new_hire_form",
    "GET /new-hires/{new_hire_id}/check-ins": "list_check_ins",
    "GET /check-ins": "list_check_ins",
    "POST /check-ins/{checkin_id}/remind": "remind_check_in",
    "GET /probation-reviews": "list_probation_reviews",
    "POST /probation-reviews/{review_id}/decision": "complete_probation_review",
    "GET /knowledge": "list_handbook_articles",
    "PUT /knowledge/{article_id}": "save_handbook_article",
    "GET /onboarding-templates": "list_onboarding_templates",
    "GET /tasks": "list_onboarding_tasks",
    "GET /tasks/{task_id}": "list_onboarding_tasks",
    "PATCH /tasks/{task_id}": "update_onboarding_task",
    "POST /new-hires/{new_hire_id}/tasks": "add_onboarding_task",
    "GET /new-hires/{new_hire_id}/equipment": "list_equipment",
    "POST /new-hires/{new_hire_id}/equipment": "plan_equipment",
    "GET /new-hires/{new_hire_id}/agenda": "get_first_week_plan",
    "POST /new-hires/{new_hire_id}/agenda": "add_first_week_item",
    "POST /new-hires/{new_hire_id}/agenda/publish": "publish_first_week_plan",
    "GET /reports/{name}": "get_onboarding_report",
    # a person decides or does these; the tool returns the page
    "POST /new-hires/{new_hire_id}/confirm": STEP,
    "POST /new-hires/{new_hire_id}/invite": STEP,
    "POST /new-hires/{new_hire_id}/withdraw": STEP,
    "POST /new-hires/{new_hire_id}/left": STEP,
    "POST /new-hires/{new_hire_id}/offers": STEP,
    "PATCH /offers/{offer_id}": STEP,
    "POST /offers/{offer_id}/send": STEP,
    "POST /offers/{offer_id}/withdraw": STEP,
    "POST /contracts/{contract_id}/approve": STEP,
    "POST /contracts/{contract_id}/void": STEP,
    "POST /contracts/{contract_id}/wet-ink": STEP,
    "POST /contracts/{contract_id}/countersign/challenge": STEP,
    "POST /contracts/{contract_id}/countersign": STEP,
    "POST /documents/{document_id}/review": STEP,
    "POST /documents/{document_id}/waive": STEP,
    "DELETE /onboarding-templates/{template_id}": STEP,
    "DELETE /equipment/{item_id}": STEP,
    "DELETE /knowledge/{article_id}": STEP,
    "PUT /settings/employer": STEP,
    "PUT /settings/signatories": STEP,
    "PUT /settings/sensitive-readers": STEP,
}
FILE = "Raw file bytes or a link to them: a tool never carries them."
FEED = "A secret calendar address for the person's own calendar app."
SENSITIVE = "Sensitive records: only a person sees or removes them, on the page."
TEXT = "What a new hire or a manager wrote in confidence; it stays on the page."
DEVELOPER = "Developer settings with an address or a secret."
LEGAL = (
    "It needs the right to change contract templates (`pazira.templates:write`), which Resana's "
    "agents do not hold; asked for in the access list."
)
LEGAL_TEXT = "The text of a contract or letter is read and compared by a person on the page."
LAWYER = "A lawyer of the company decides it."
ACCESS = "A setting about privacy or signing; a person changes it on the settings page."
PRIVATE_VIEW = (
    "Private filter names and queries belong to the signed-in person. "
    "Only they can use their pinned views."
)
NO_TOOL = {
    "GET /members/hiring": "Only a human HR user can see the employee codes in this picker.",
    "GET /saved-hire-views": PRIVATE_VIEW,
    "POST /saved-hire-views": PRIVATE_VIEW,
    "DELETE /saved-hire-views/{view_id}": PRIVATE_VIEW,
    "GET /calendar.ics": FILE,
    "GET /new-hires/{new_hire_id}/agenda.ics": FILE,
    "GET /tasks/feed.ics": FEED,
    "POST /tasks/feed": FEED,
    "DELETE /tasks/feed": FEED,
    "GET /files/{token}": FILE,
    "GET /contracts/{contract_id}/pdf": FILE,
    "GET /contracts/{contract_id}/certificate": FILE,
    "PUT /offers/{offer_id}/document": FILE,
    "POST /new-hires/import": FILE,
    "GET /new-hires/import/{import_id}": FILE,
    "GET /new-hires/{new_hire_id}/export": FILE,
    "POST /exports": FILE,
    "GET /exports/{export_id}": FILE,
    "GET /documents/{document_id}": SENSITIVE,
    "GET /documents/{document_id}/view-url": SENSITIVE,
    "POST /documents/{document_id}/download": SENSITIVE,
    "DELETE /documents/{document_id}": SENSITIVE,
    "GET /settings/sensitive-readers": SENSITIVE,
    "GET /offers/{offer_id}": "It shows pay; `get_onboarding_status` says where the offer stands.",
    "GET /offers/{offer_id}/evidence": "It shows where and how a person answered an offer.",
    "GET /contracts/{contract_id}/change-requests": TEXT,
    "GET /probation-reviews/{review_id}": TEXT,
    "PUT /probation-reviews/{review_id}/form": TEXT,
    "POST /probation-reviews/{review_id}/letter": "The people who decided issue the letter.",
    "POST /check-ins/{checkin_id}/responses": "A person answers their own check-in.",
    "POST /new-hires/{new_hire_id}/start-date": "HR must review bookings and signatures.",
    "POST /new-hires/bulk": "Only a person does it for many people; each step has its own tool.",
    "DELETE /new-hires/{new_hire_id}": "Deleting a person's record is done on the page.",
    "DELETE /agenda-items/{item_id}": "Deleting is done on the new hire's page.",
    "GET /contracts/bulk-send/{batch_id}": "The bulk page shows it while a person confirms.",
    "POST /contracts/bulk-send/{batch_id}/confirm": "Only a person sends many contracts at once.",
    "GET /signatures/pending": "Only the signatory sees what waits for their own signature.",
    "GET /me": "The signed-in person; every call already carries who it is for.",
    "GET /settings/signatories": ACCESS,
    "PUT /settings/signing": ACCESS,
    "PUT /settings/retention": ACCESS,
    "PUT /settings/probation": "It says who decides about probation; changed on the page.",
    "GET /webhooks": DEVELOPER,
    "POST /webhooks": DEVELOPER,
    "GET /webhooks/{webhook_id}": DEVELOPER,
    "PATCH /webhooks/{webhook_id}": DEVELOPER,
    "DELETE /webhooks/{webhook_id}": DEVELOPER,
    "POST /webhooks/{webhook_id}/test": DEVELOPER,
    "POST /webhooks/{webhook_id}/rotate-secret": DEVELOPER,
    "GET /webhooks/{webhook_id}/deliveries": DEVELOPER,
    "GET /base-templates": "Part of `list_contract_templates`.",
    "GET /contract-templates/{template_id}": "Part of `list_contract_templates`.",
    "GET /template-versions/{version_id}": LEGAL_TEXT,
    "GET /template-versions/{version_id}/comments": LEGAL_TEXT,
    "GET /template-versions/{version_id}/diff": LEGAL_TEXT,
    "GET /legal-parameters": LEGAL_TEXT,
    "GET /letter-templates": LEGAL_TEXT,
    "POST /contract-templates": LEGAL,
    "PATCH /contract-templates/{template_id}": LEGAL,
    "POST /contract-templates/{template_id}/versions": LEGAL,
    "POST /contract-templates/{template_id}/rebase": LEGAL,
    "PATCH /template-versions/{version_id}": LEGAL,
    "POST /template-versions/{version_id}/submit-review": LEGAL,
    "POST /template-versions/{version_id}/comments": LEGAL,
    "POST /template-versions/{version_id}/approve": LAWYER,
    "POST /template-versions/{version_id}/request-changes": LAWYER,
    "POST /template-versions/{version_id}/retire": LAWYER,
    "POST /template-versions/{version_id}/preview": FILE,
    "POST /letter-templates": LEGAL,
    "PATCH /letter-templates/{letter_template_id}": LEGAL,
}


def covered() -> dict[str, tuple[str, str]]:
    found = {route: (tool, CATALOG[tool][0].value) for route, tool in OTHER_TOOLS.items()}
    for action in ACTIONS.values():
        found[action.route] = (action.name, action.kind)
    return found


def document(described: dict[str, str]) -> str:
    """``described``: each tool's description, as the MCP server lists it."""
    lines = [
        "# What an assistant can do in Pazira",
        "",
        "Written by `python scripts/agent_actions.py` from `apps/api/src/pazira_api/mcp`. A test "
        "compares it with the API's routes, so a new action needs a tool or a reason.",
        "",
        "Classes: `read` looks. `write` changes something inside the company. `outward` reaches "
        "another person or changes what they see, and waits for a person's yes in Resana. "
        "`critical` is a person's own decision: the tool only returns the page.",
        "",
        f"Tools: {len(described)}.",
        "",
        "## Tools",
        "",
        "| Tool | Class | What it does |",
        "| --- | --- | --- |",
    ]
    for name in sorted(described):
        first = " ".join(described[name].split()).split(". ")[0].rstrip(".").replace("|", "/")
        lines.append(f"| `{name}` | {CATALOG[name][0].value} | {first}. |")
    lines += [
        "",
        "## Actions of the pages",
        "",
        "| Address | Tool | Class |",
        "| --- | --- | --- |",
    ]
    for route, (tool, kind) in sorted(covered().items(), key=lambda x: x[0].split(" ")[::-1]):
        lines.append(f"| `{route}` | `{tool}` | {kind} |")
    lines += ["", "## Without a tool", "", "| Address | Reason |", "| --- | --- |"]
    for route, reason in sorted(NO_TOOL.items(), key=lambda x: x[0].split(" ")[::-1]):
        lines.append(f"| `{route}` | {reason} |")
    return "\n".join(lines) + "\n"
