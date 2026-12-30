"""Pazira's onboarding copilot: answers from the company handbook, and a welcome kit for HR.

The handbook lives in the organisation's settings (HR writes it once). A new hire asks in their
own words, in Persian or English, and gets an answer grounded in the company's own text, with its
sources. The closest articles are found by Resana Core's AI layer (``/ai/rerank``: embeddings when
a model answers, BM25 otherwise); Pazira keeps the text itself and ranks it locally when Core is
unavailable. Every model call goes through Core: budgets, PII masking and the audit trail stay in
one place. When no model answers, the portal still shows the closest handbook passages; nothing
here invents a policy.
"""

import asyncio
import contextlib
import re
from datetime import UTC, datetime
from typing import Any

import structlog

from pazira_api.domain.lifecycle import DomainError
from pazira_api.errors import Problem
from pazira_api.models import NewHire
from pazira_api.services import settings as org
from pazira_api.services.context import Ctx

log = structlog.get_logger()

MAX_ARTICLES = 100
MIN_SCORE = 0.2  # of the best match (BM25) or the cosine (embeddings) an article must reach
ARTICLE_CHARS = 1500  # what of an article is ranked and shown to the model
HITS = 4
ANSWER = "prompts/pazira/handbook_answer"
WELCOME = "prompts/pazira/welcome_kit"

PROMPTS: dict[str, dict[str, Any]] = {
    ANSWER: {
        "title": "Answer a new hire's question from the company handbook",
        "system": (
            "You are Pazira, the onboarding assistant of "
            "{{ input.get('company') or 'the company' }}. Answer the new hire's question using "
            "only the numbered handbook passages. If the passages do not answer it, say so in "
            "one sentence and suggest asking HR"
            "{% if input.get('hr_contact') %} ({{ input.hr_contact }}){% endif %}. Never invent a "
            "policy, number, date, place or name. Answer in {{ language }}, warmly and in at "
            "most 120 words. List in `used` the numbers of the passages you relied on, and set "
            "`confident` to false when the passages do not really answer the question."
        ),
        "user": (
            "Question: {{ input.question }}\n\nPassages:\n"
            "{% for p in input.passages %}[{{ loop.index }}] {{ p.title }}: {{ p.text }}\n"
            "{% endfor %}"
        ),
        "output_schema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["answer", "used", "confident"],
            "properties": {
                "answer": {"type": "string"},
                "used": {"type": "array", "items": {"type": "integer"}},
                "confident": {"type": "boolean"},
            },
        },
        "params": {"temperature": 0.1, "max_tokens": 700},
    },
    WELCOME: {
        "title": "Draft a welcome message and a first-week plan for a new hire",
        "system": (
            "You write the welcome message and a five-day first-week plan for a new hire at "
            "{{ input.get('company') or 'the company' }}. Be warm and specific to the role and "
            "team, inclusive, and free of assumptions about gender, age, religion or "
            "background. Use only the facts given: no invented names, perks, numbers or places. "
            "message_fa is "
            "fluent, friendly Persian in the respectful tone of Iranian workplaces; message_en "
            "says the same in English. Each message is at most 90 words and starts directly with "
            "the greeting, without religious or ceremonial openings. buddy_tips are short, "
            "practical tips for the person's onboarding buddy."
        ),
        "user": (
            "New hire: {{ input.first_name }}\nRole: {{ input.role }}\n"
            "Team: {{ input.get('team') or 'not given' }}\n"
            "Manager: {{ input.get('manager') or 'not given' }}\n"
            "Start date: {{ input.start_date }}\n"
            "Work mode: {{ input.get('work_mode') or 'not given' }}\n"
            "Onboarding tasks already planned:\n"
            "{% for t in input.get('tasks') or [] %}- {{ t }}\n{% else %}- none yet\n{% endfor %}"
        ),
        "output_schema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["message_fa", "message_en", "first_week", "buddy_tips"],
            "properties": {
                "message_fa": {"type": "string"},
                "message_en": {"type": "string"},
                "first_week": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "additionalProperties": False,
                        "required": ["day", "focus_fa", "focus_en"],
                        "properties": {
                            "day": {"type": "integer"},
                            "focus_fa": {"type": "string"},
                            "focus_en": {"type": "string"},
                        },
                    },
                },
                "buddy_tips": {"type": "array", "items": {"type": "string"}},
            },
        },
        "params": {"temperature": 0.4, "max_tokens": 1400},
    },
}


async def register_prompts(platform: Any, *, shutdown: asyncio.Event | None = None) -> bool:
    for prompt_id, spec in PROMPTS.items():
        if shutdown is not None and shutdown.is_set():
            return False
        await platform.register_prompt(prompt_id, spec)
    return True


async def register_prompts_until_done(
    platform: Any,
    *,
    attempts: int = 40,
    delay: float = 2.0,
    shutdown: asyncio.Event | None = None,
) -> bool:
    """Register the prompts at Core, retrying until Core answers; never raises, so a Core that is
    not up yet cannot stop the API from starting."""
    for attempt in range(attempts):
        try:
            if not await register_prompts(platform, shutdown=shutdown):
                return False
        except (Problem, OSError) as exc:
            log.warning("prompt_registration_retry", attempt=attempt + 1, error=repr(exc)[:200])
            if attempt + 1 == attempts:
                break
            pause = min(delay * 2**attempt, 30.0)
            if shutdown is None:
                await asyncio.sleep(pause)
            else:
                try:
                    await asyncio.wait_for(shutdown.wait(), timeout=pause)
                except TimeoutError:
                    continue
                return False
            continue
        log.info("prompts_registered", prompts=len(PROMPTS))
        return True
    log.error("prompt_registration_gave_up")
    return False


async def articles(ctx: Ctx) -> list[dict[str, Any]]:
    row = await org.org_settings(ctx.session, ctx.tenant_id)
    return list(row.knowledge or [])


async def put_article(ctx: Ctx, article_id: str, title: str, body: str) -> dict[str, Any]:
    row = await org.org_settings(ctx.session, ctx.tenant_id)
    others = [a for a in (row.knowledge or []) if a["id"] != article_id]
    if len(others) >= MAX_ARTICLES:
        raise DomainError("limit-reached", "The handbook holds at most 100 articles", 422)
    article = {
        "id": article_id,
        "title": title.strip(),
        "body": body.strip(),
        "updated_at": datetime.now(UTC).isoformat(),
        "updated_by": ctx.actor,
    }
    row.knowledge = sorted([*others, article], key=lambda a: str(a["title"]))
    row.version += 1
    await ctx.session.flush()
    ctx.audit("knowledge.update", f"knowledge:{article_id}")
    return article


async def delete_article(ctx: Ctx, article_id: str) -> None:
    row = await org.org_settings(ctx.session, ctx.tenant_id)
    kept = [a for a in (row.knowledge or []) if a["id"] != article_id]
    if len(kept) == len(row.knowledge or []):
        raise DomainError("not-found", "Not found", 404)
    row.knowledge = kept
    row.version += 1
    await ctx.session.flush()
    ctx.audit("knowledge.delete", f"knowledge:{article_id}")


_WORD = re.compile(r"[\w\u0600-\u06ff]{3,}")


def rank_locally(query: str, documents: list[str]) -> list[tuple[int, float]]:
    """Words shared with the question, as a share of the question's words: what ranks the
    handbook when Core's AI layer cannot."""
    wanted = set(_WORD.findall(query.lower()))
    if not wanted:
        return []
    scored = [
        (index, len(wanted & set(_WORD.findall(text.lower()))) / len(wanted))
        for index, text in enumerate(documents)
    ]
    return sorted((hit for hit in scored if hit[1] > 0), key=lambda hit: -hit[1])


async def closest(ctx: Ctx, question: str, patience: float | None = None) -> list[dict[str, Any]]:
    """The handbook articles that answer the question best, with their ranking score."""
    found = await articles(ctx)
    if not found:
        return []
    texts = [f"{a['title']}\n{str(a['body'])[:ARTICLE_CHARS]}" for a in found]
    ranked = None
    with contextlib.suppress(TimeoutError):
        async with asyncio.timeout(patience):
            ranked = await ctx.platform.rank_documents(
                org_id=ctx.tenant_id, query=question, documents=texts, top_n=HITS * 2
            )
    ranking = rank_locally(question, texts) if ranked is None else ranked  # None: Core is down
    return [{**found[index], "score": score} for index, score in ranking if score >= MIN_SCORE][
        :HITS
    ]


async def ask(
    ctx: Ctx, question: str, locale: str, *, patience: float | None = None
) -> dict[str, Any]:
    """With ``patience`` the passages come back without the model's answer after that time."""
    hits = await closest(ctx, question, patience and patience / 3)
    sources = [{"id": str(h["id"]), "title": str(h.get("title") or "")} for h in hits]
    if not hits:
        return {"answer": None, "found": False, "ai": False, "sources": [], "passages": []}
    row = await org.org_settings(ctx.session, ctx.tenant_id)
    passages = [
        {"title": str(h.get("title") or ""), "text": str(h["body"])[:ARTICLE_CHARS]} for h in hits
    ]
    result = None
    with contextlib.suppress(TimeoutError):
        async with asyncio.timeout(patience):
            result = await ctx.platform.run_prompt(
                prompt_id=ANSWER,
                payload={
                    "question": question,
                    "passages": passages,
                    "company": org.section(row, "employer").get("legal_name") or "",
                    "hr_contact": org.section(row, "portal").get("hr_contact") or "",
                },
                org_id=ctx.tenant_id,
                locale=locale,
            )
    if result is None:
        return {
            "answer": None,
            "found": True,
            "ai": False,
            "sources": sources,
            "passages": passages[:2],
        }
    used = [i for i in result.get("used") or [] if isinstance(i, int) and 1 <= i <= len(hits)]
    return {
        "answer": str(result.get("answer") or "").strip() or None,
        "found": bool(result.get("confident")),
        "ai": True,
        "sources": [sources[i - 1] for i in dict.fromkeys(used)] or sources[:1],
        "passages": [],
    }


async def welcome_kit(ctx: Ctx, hire: NewHire, tasks: list[str]) -> dict[str, Any]:
    row = await org.org_settings(ctx.session, ctx.tenant_id)
    manager = ""
    if hire.manager_user_id:
        with contextlib.suppress(Problem):
            manager = (await ctx.platform.get_user(hire.manager_user_id)).name or ""
    first_name = (hire.name_fa or "").split(" ")[0] or (hire.name_fa or "")
    payload = {
        "first_name": first_name,
        "role": hire.position_title or "",
        "team": hire.department or "",
        "manager": manager,
        "start_date": hire.start_date.isoformat(),
        "work_mode": hire.location or "",
        "tasks": tasks[:12],
        "company": org.section(row, "employer").get("legal_name") or "",
    }
    result = await ctx.platform.run_prompt(
        prompt_id=WELCOME, payload=payload, org_id=ctx.tenant_id, locale="fa"
    )
    ctx.audit("new_hire.welcome_kit", f"new_hire:{hire.id}", ai=result is not None)
    if result is None:
        return {
            "ai": False,
            "message_fa": f"{first_name} عزیز، خوش آمدی! خوشحالیم که از "
            f"{payload['start_date']} کنار ما هستی.",
            "message_en": f"Welcome, {first_name}! We are glad to have you with us.",
            "first_week": [],
            "buddy_tips": [],
        }
    return {
        "ai": True,
        "message_fa": str(result.get("message_fa") or ""),
        "message_en": str(result.get("message_en") or ""),
        "first_week": [
            {
                "day": int(item.get("day") or i + 1),
                "focus_fa": str(item.get("focus_fa") or ""),
                "focus_en": str(item.get("focus_en") or ""),
            }
            for i, item in enumerate(result.get("first_week") or [])
            if isinstance(item, dict)
        ][:5],
        "buddy_tips": [str(t) for t in result.get("buddy_tips") or []][:4],
    }
