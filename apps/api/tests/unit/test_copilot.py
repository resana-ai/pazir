"""The copilot's own logic with a stand-in for Core's language model (the model paths: Core's
suite has no model, so its answers cannot be asserted live): ranking, grounding and fallbacks.
Everything that talks to Core is tested against Core (tests/integration/test_copilot.py)."""

import asyncio
from types import SimpleNamespace
from typing import Any

import pytest

from pazira_api.errors import Problem
from pazira_api.services import copilot
from pazira_api.services import settings as org_settings

pytestmark = pytest.mark.anyio

ARTICLES = [
    {"id": "parking", "title": "Parking", "body": "The parking card is at the basement desk."},
    {"id": "leave", "title": "Leave", "body": "Two days of leave a month; ask your manager."},
    {"id": "laptop", "title": "Laptop", "body": "IT prepares your laptop before day one."},
]


class Model:
    """What Core's AI layer answers: a ranking and a structured answer, or nothing."""

    def __init__(self, ranking: list[tuple[int, float]] | None, answer: dict[str, Any] | None):
        self.ranking, self.answer = ranking, answer
        self.asked: list[tuple[str, Any]] = []

    async def rank_documents(self, **kwargs: Any) -> list[tuple[int, float]] | None:
        self.asked.append(("rank", kwargs["query"]))
        return self.ranking

    async def run_prompt(self, **kwargs: Any) -> dict[str, Any] | None:
        self.asked.append(("prompt", kwargs["payload"]["passages"]))
        return self.answer

    async def register_prompt(self, prompt_id: str, spec: dict[str, Any]) -> None:
        self.asked.append(("register", prompt_id))


@pytest.fixture
def ctx(monkeypatch: pytest.MonkeyPatch) -> Any:
    async def articles(_: Any) -> list[dict[str, Any]]:
        return ARTICLES

    async def settings(*_: Any) -> Any:
        return SimpleNamespace()

    monkeypatch.setattr(copilot, "articles", articles)
    monkeypatch.setattr(org_settings, "org_settings", settings)
    monkeypatch.setattr(
        org_settings, "section", lambda *_: {"legal_name": "Acme", "hr_contact": ""}
    )
    return lambda model: SimpleNamespace(platform=model, tenant_id="org_1", session=None)


async def test_the_models_answer_is_grounded_in_the_passages_it_used(ctx: Any) -> None:
    model = Model(
        [(0, 0.9), (2, 0.1)], {"answer": " Ask reception. ", "used": [1], "confident": True}
    )
    answer = await copilot.ask(ctx(model), "where is the parking card?", "en")
    assert answer == {
        "answer": "Ask reception.",
        "found": True,
        "ai": True,
        "sources": [{"id": "parking", "title": "Parking"}],
        "passages": [],
    }
    # the weak match (0.1) never reaches the model
    assert [p["title"] for p in model.asked[-1][1]] == ["Parking"]


async def test_a_model_that_is_not_sure_says_so_and_a_missing_one_leaves_the_passages(
    ctx: Any,
) -> None:
    unsure = Model([(1, 0.5)], {"answer": "Not in the handbook.", "used": [9], "confident": False})
    answer = await copilot.ask(ctx(unsure), "salary advance", "en")
    assert (answer["found"], answer["ai"]) == (False, True)
    assert answer["sources"] == [{"id": "leave", "title": "Leave"}]  # never an invented source

    silent = Model([(1, 0.5)], None)
    answer = await copilot.ask(ctx(silent), "leave", "en")
    assert answer["answer"] is None
    assert (answer["found"], answer["ai"]) == (True, False)
    assert answer["passages"] == [{"title": "Leave", "text": ARTICLES[1]["body"]}]
    assert (await copilot.ask(ctx(Model([], None)), "anything", "en"))["found"] is False


async def test_the_handbook_is_ranked_here_when_core_cannot(ctx: Any) -> None:
    model = Model(None, None)  # Core's AI layer is down
    answer = await copilot.ask(ctx(model), "when is my laptop ready", "en")
    assert [s["id"] for s in answer["sources"]] == ["laptop"]
    assert (
        copilot.rank_locally("a b", ["a b c"]) == []
    )  # words under three letters count for nothing
    assert copilot.rank_locally("parking card", ["no match", "the parking card"]) == [(1, 1.0)]


class Down:
    def __init__(self, failures: int) -> None:
        self.failures = failures
        self.registered: list[str] = []

    async def register_prompt(self, prompt_id: str, spec: dict[str, Any]) -> None:
        if self.failures:
            self.failures -= 1
            raise Problem(503, "upstream-unavailable", "Resana Core is unavailable")
        self.registered.append(prompt_id)


async def test_shutdown_wakes_registration_backoff_without_another_call() -> None:
    shutdown = asyncio.Event()
    core = Down(failures=2)
    task = asyncio.create_task(
        copilot.register_prompts_until_done(core, delay=25.0, shutdown=shutdown)
    )
    await asyncio.sleep(0)
    assert core.failures == 1
    shutdown.set()
    assert await asyncio.wait_for(task, timeout=1) is False
    assert core.failures == 1
    assert not core.registered


async def test_prompts_are_registered_once_core_answers_and_never_stop_the_api() -> None:
    core = Down(failures=2)
    assert await copilot.register_prompts_until_done(core, delay=0) is True
    assert sorted(core.registered) == sorted(copilot.PROMPTS)
    assert await copilot.register_prompts_until_done(Down(failures=9), attempts=2, delay=0) is False
