"""Which of Core's notice topics each template belongs to.

A person chooses once in Core, by topic, what also reaches their e-mail, chats and phone
(``topic`` on ``POST /notifications``). A template without a topic stays in the bell and in the
channels it names.
"""

TOPICS = {
    "agenda_published": "candidate_step",
    "agenda_updated": "candidate_step",
    "checkin_opened": "deadline",
    "checkin_reminder": "deadline",
    "contract_awaiting_employer": "approval_requested",
    "contract_change_requested": "offer_decision",
    "contract_completed": "offer_decision",
    "contract_deadline_passed": "deadline",
    "contract_declined": "offer_decision",
    "contract_reminder": "deadline",
    "contract_sent": "candidate_step",
    "correction_requested": "candidate_step",
    "document_missing": "deadline",
    "document_rejected": "candidate_step",
    "document_requested": "candidate_step",
    "document_uploaded": "candidate_step",
    "draft_from_source": "candidate_step",
    "equipment_handed_over": "candidate_step",
    "erasure_requested": "approval_requested",
    "erasure_scheduled": "deadline",
    "first_day": "candidate_step",
    "first_week_published": "candidate_step",
    "hire_without_details": "candidate_step",
    "letter_published": "candidate_step",
    "offer_accepted": "offer_decision",
    "offer_declined": "offer_decision",
    "offer_expired": "offer_decision",
    "offer_withdrawn": "offer_decision",
    "probation_alert": "deadline",
    "probation_due_no_decision": "deadline",
    "readiness_digest": "deadline",
    "role_holder_left": "deadline",
    "signatory_expiring": "deadline",
    "task_assigned": "mention",
    "task_due": "deadline",
    "task_escalated": "deadline",
    "task_overdue": "deadline",
    "task_reassigned": "mention",
    "template_review_requested": "approval_requested",
    "welcome_before_start": "candidate_step",
}


def topic_of(template: str | None) -> str | None:
    return TOPICS.get((template or "").rpartition(".")[2])
