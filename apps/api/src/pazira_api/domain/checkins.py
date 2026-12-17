"""30/60/90-day check-ins: default questions, answer validation and privacy-safe aggregates.

No sentiment analysis and no attrition-risk score (product doc §2 س۴): answers are shown to the
people allowed to see them and aggregated only for groups of at least five people.
"""

from collections.abc import Mapping, Sequence
from statistics import mean
from typing import Any

from pazira_api.domain.lifecycle import DomainError

MIN_GROUP = 5

DEFAULT_QUESTIONS: dict[str, list[dict[str, Any]]] = {
    "new_hire": [
        {
            "id": "role_clarity",
            "type": "scale",
            "text_fa": "چقدر می‌دانید از شما چه انتظاری هست؟",
            "text_en": "How clear is what is expected of you?",
            "required": True,
        },
        {
            "id": "tools_access",
            "type": "scale",
            "text_fa": "ابزارها و دسترسی‌های لازم را دارید؟",
            "text_en": "Do you have the tools and access you need?",
            "required": True,
        },
        {
            "id": "team_connection",
            "type": "scale",
            "text_fa": "ارتباطتان با تیم چطور است؟",
            "text_en": "How connected do you feel to your team?",
            "required": True,
        },
        {
            "id": "workload",
            "type": "choice",
            "options": ["low", "right", "high"],
            "text_fa": "حجم کار برایتان چطور است؟",
            "text_en": "How is your workload?",
            "required": True,
        },
        {
            "id": "anything_else",
            "type": "text",
            "text_fa": "چیزی هست که بخواهید بگویید؟",
            "text_en": "Anything you would like to tell us?",
            "required": False,
        },
    ],
    "manager": [
        {
            "id": "goal_progress",
            "type": "scale",
            "text_fa": "پیشرفت هدف‌های تعیین‌شده چطور است؟",
            "text_en": "How is progress on the agreed goals?",
            "required": True,
        },
        {
            "id": "support_needed",
            "type": "text",
            "text_fa": "چه حمایتی لازم است؟",
            "text_en": "What support is needed?",
            "required": False,
        },
    ],
}


def validate_answers(
    questions: Sequence[Mapping[str, Any]], answers: Mapping[str, Any]
) -> dict[str, Any]:
    """Return clean answers; scale 1–5, choice from options, text ≤ 2,000 characters."""
    clean: dict[str, Any] = {}
    for question in questions:
        qid, kind = str(question["id"]), str(question["type"])
        value = answers.get(qid)
        if value is None or value == "":
            if question.get("required"):
                raise DomainError(
                    "checkin-answer-missing", "A required answer is missing", 422, question_id=qid
                )
            continue
        if kind == "scale":
            if isinstance(value, bool) or int(value) not in range(1, 6):
                raise DomainError(
                    "validation-error", "Scale answers are 1 to 5", 422, question_id=qid
                )
            clean[qid] = int(value)
        elif kind == "choice":
            if str(value) not in question.get("options", []):
                raise DomainError(
                    "validation-error", "Not one of the options", 422, question_id=qid
                )
            clean[qid] = str(value)
        else:
            text = str(value).strip()
            if len(text) > 2000:
                raise DomainError("validation-error", "Answer too long", 422, question_id=qid)
            clean[qid] = text
    return clean


def split_free_text(
    questions: Sequence[Mapping[str, Any]], answers: Mapping[str, Any]
) -> tuple[dict[str, Any], dict[str, str]]:
    """(structured answers kept in clear for aggregates, free text that is stored encrypted)."""
    text_ids = {str(q["id"]) for q in questions if q["type"] == "text"}
    structured = {k: v for k, v in answers.items() if k not in text_ids}
    free = {k: str(v) for k, v in answers.items() if k in text_ids}
    return structured, free


def aggregate(responses: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Mean of each scale question and option counts; hidden below five respondents."""
    if len(responses) < MIN_GROUP:
        return {"respondents": len(responses), "hidden": True}
    scales: dict[str, list[int]] = {}
    choices: dict[str, dict[str, int]] = {}
    for answers in responses:
        for key, value in answers.items():
            if isinstance(value, int) and not isinstance(value, bool):
                scales.setdefault(key, []).append(value)
            elif isinstance(value, str):
                choices.setdefault(key, {}).setdefault(value, 0)
                choices[key][value] += 1
    return {
        "respondents": len(responses),
        "hidden": False,
        "means": {key: round(mean(values), 2) for key, values in scales.items()},
        "choices": choices,
    }
