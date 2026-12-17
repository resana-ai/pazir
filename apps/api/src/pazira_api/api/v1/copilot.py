"""The onboarding copilot: HR's handbook, "Ask Pazira" for new hires, and AI welcome kits.

Answers come from Resana Core's AI layer: it ranks the handbook's articles against the question
(``/ai/rerank``) and runs a registered prompt over the best ones. A person always decides — the
welcome kit is a draft for HR, and the portal shows the sources of every answer.
"""

from typing import Annotated, Literal

from fastapi import APIRouter, Path, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from pazira_api.api.v1._shared import (
    NewHiresWrite,
    PortalNoConsentRead,
    SettingsRead,
    SettingsWrite,
)
from pazira_api.idempotency import IdempotentRoute
from pazira_api.models import Task
from pazira_api.ratelimit import limit
from pazira_api.services import copilot, lifecycle

router = APIRouter(tags=["copilot"], route_class=IdempotentRoute)

ArticleId = Annotated[str, Path(pattern=r"^[a-z0-9][a-z0-9-]{0,59}$")]


class ArticleIn(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    body: str = Field(min_length=10, max_length=20_000)


class ArticleOut(BaseModel):
    id: str
    title: str
    body: str
    updated_at: str
    updated_by: str | None = None


class ArticleList(BaseModel):
    items: list[ArticleOut]


class AskIn(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    locale: Literal["fa", "en"] = "fa"


class Source(BaseModel):
    id: str
    title: str


class Passage(BaseModel):
    title: str
    text: str


class AskOut(BaseModel):
    answer: str | None = Field(description="The grounded answer; null when no model answered")
    found: bool = Field(description="The handbook answers the question")
    ai: bool = Field(description="A language model wrote the answer")
    sources: list[Source]
    passages: list[Passage] = Field(description="Closest handbook text when no model answered")


class FirstWeekDay(BaseModel):
    day: int
    focus_fa: str
    focus_en: str


class WelcomeKitOut(BaseModel):
    ai: bool
    message_fa: str
    message_en: str
    first_week: list[FirstWeekDay]
    buddy_tips: list[str]


@router.get("/knowledge", summary="The company handbook behind Ask Pazira")
async def list_articles(ctx: SettingsRead) -> ArticleList:
    ctx.require_hr()
    return ArticleList(items=[ArticleOut.model_validate(a) for a in await copilot.articles(ctx)])


@router.put("/knowledge/{article_id}", summary="Write a handbook article")
async def put_article(article_id: ArticleId, body: ArticleIn, ctx: SettingsWrite) -> ArticleOut:
    ctx.require_hr()
    article = await copilot.put_article(ctx, article_id, body.title, body.body)
    return ArticleOut.model_validate(article)


@router.delete(
    "/knowledge/{article_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove a handbook article",
)
async def delete_article(article_id: ArticleId, ctx: SettingsWrite) -> Response:
    ctx.require_hr()
    await copilot.delete_article(ctx, article_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/portal/ask",
    summary="Ask Pazira: an answer from the company handbook (before consent too)",
)
async def ask(body: AskIn, ctx: PortalNoConsentRead, response: Response) -> AskOut:
    await limit(ctx.counter, f"portal-ask:{ctx.actor}", max_hits=20, window_seconds=60)
    response.headers["Cache-Control"] = "no-store"
    return AskOut.model_validate(await copilot.ask(ctx, body.question, body.locale))


@router.post(
    "/new-hires/{new_hire_id}/welcome-kit",
    summary="AI draft of a welcome message and first-week plan (HR reviews it)",
)
async def welcome_kit(new_hire_id: str, ctx: NewHiresWrite) -> WelcomeKitOut:
    ctx.require_hr()
    hire = await lifecycle.get_hire(ctx, new_hire_id)
    lifecycle.ensure_can_see(ctx, hire)
    titles = (
        await ctx.session.scalars(
            select(Task.title_fa).where(Task.new_hire_id == hire.id).limit(12)
        )
    ).all()
    return WelcomeKitOut.model_validate(await copilot.welcome_kit(ctx, hire, list(titles)))
