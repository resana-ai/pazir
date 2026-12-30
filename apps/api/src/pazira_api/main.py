import asyncio
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager, suppress
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import Redis
from starlette.routing import Route

from pazira_api import __version__, problems
from pazira_api.api.v1 import router as v1
from pazira_api.db import create_sessionmaker
from pazira_api.errors import install_problem_handlers, problem_only_openapi
from pazira_api.health import router as health
from pazira_api.idempotency import MemoryStore, RedisStore
from pazira_api.mcp import ToolDeps, build_mcp
from pazira_api.mcp.once import RedisKeep
from pazira_api.observability import setup_telemetry
from pazira_api.platform import Platform
from pazira_api.ratelimit import MemoryCounter, RedisCounter
from pazira_api.runtime import Runtime
from pazira_api.services import copilot
from pazira_api.settings import Settings, get_settings
from pazira_api.spare import Spare
from pazira_api.storage import build_vault
from pazira_api.textguard import TextGuard
from pazira_common.body_limit import BodyLimit

REGISTRATION_GRACE_SECONDS = 2.0

TAGS = [
    ("me", "The calling user and what they may do in Pazira"),
    ("new-hires", "New hires: register, import, invite, withdraw, timeline and readiness"),
    ("offers", "Stand-alone offers (sending is a person's act)"),
    ("templates", "Contract and letter templates, versions, legal review and legal parameters"),
    ("contracts", "Contracts, the signing ceremony, wet-ink, voiding and bulk send"),
    ("documents", "Documents, personal information and bank account (sensitive access)"),
    ("onboarding", "Onboarding templates, tasks, equipment, first-week agenda and team"),
    ("check-ins", "30/60/90-day check-ins"),
    ("probation", "Probation reviews and the human decision"),
    ("reports", "Reports and exports"),
    ("settings", "Organisation settings and customer webhooks"),
    ("portal", "The new hire's own portal (their token only)"),
    ("files", "Short-lived signed file links"),
    ("ops", "Resana operations: metadata only"),
]


def build_platform(settings: Settings) -> Platform:
    from pazira_api.platform.http import HttpPlatform

    return HttpPlatform(settings)


def create_app(platform: Platform | None = None) -> FastAPI:
    settings = get_settings()
    engine, sessionmaker = create_sessionmaker(
        str(settings.database_url),
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
    )
    platform = platform or build_platform(settings)
    vault = build_vault(settings)
    redis = (
        Redis.from_url(str(settings.redis_url), socket_connect_timeout=2, socket_timeout=2)
        if settings.redis_url
        else None
    )
    counter: Any = MemoryCounter()
    if redis:
        counter = Spare(RedisCounter(redis), counter)
    tool_deps = ToolDeps(
        sessionmaker=sessionmaker,
        platform=platform,
        settings=settings,
        vault=vault,
        counter=counter,
    )
    mcp_server, mcp_app = build_mcp(settings, tool_deps)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        store: Any = MemoryStore()
        if redis:
            tool_deps.calls = RedisKeep(redis)
            store = Spare(RedisStore(redis), store)
        app.state.idempotency = store
        async with AsyncExitStack() as resources:
            resources.push_async_callback(engine.dispose)
            resources.push_async_callback(platform.aclose)
            if redis is not None:
                resources.push_async_callback(redis.aclose)
            await resources.enter_async_context(mcp_server.session_manager.run())
            # Registration retries in the background while Core starts. Drain any in-flight
            # request before closing the client or leaving the server's cancellation scope.
            shutdown = asyncio.Event()
            registration = asyncio.create_task(
                copilot.register_prompts_until_done(platform, shutdown=shutdown)
            )
            try:
                yield
            finally:
                app.state.shutting_down = True
                shutdown.set()
                try:
                    await asyncio.wait({registration}, timeout=REGISTRATION_GRACE_SECONDS)
                finally:
                    if not registration.done():
                        registration.cancel()
                    with suppress(asyncio.CancelledError):
                        await registration

    app = FastAPI(
        title="pazira API",
        version=__version__,
        description=(
            "Pazira (پذیرا) — onboarding and contracts for new hires, part of Resana AI. "
            "Conventions (auth, X-Resana-Org, pagination, ETag/If-Match, Idempotency-Key, "
            "RFC 9457 problems, ids, time and money): README §7 of the Resana docs."
        ),
        lifespan=lifespan,
        openapi_tags=[{"name": name, "description": text} for name, text in TAGS],
        generate_unique_id_function=lambda route: route.name,  # operationId = function name
    )
    tool_deps.app = app
    app.state.sessionmaker = sessionmaker
    app.state.platform = platform
    app.state.settings = settings
    app.state.vault = vault
    app.state.counter = counter
    app.state.runtime = Runtime(
        settings=settings,
        platform=platform,
        vault=vault,
        counter=counter,
        sessionmaker=sessionmaker,
    )
    install_problem_handlers(app)
    problems.install(app)
    problem_only_openapi(app)
    app.add_middleware(TextGuard)  # inside CORS, so its 422 carries the CORS headers too
    app.add_middleware(BodyLimit)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=[
            "ETag",
            "Location",
            "RateLimit-Limit",
            "RateLimit-Remaining",
            "RateLimit-Reset",
        ],
    )
    app.include_router(health)
    app.include_router(v1, prefix="/v1")
    # Core posts to /mcp without following redirects. Older clients use /mcp/.
    for path in ("/mcp", "/mcp/"):
        app.router.routes.append(Route(path, endpoint=mcp_app))
    setup_telemetry(
        app,
        service_name="pazira-api",
        endpoint=settings.otel_endpoint,
        log_level=settings.log_level,
    )
    return app


def __getattr__(name: str) -> FastAPI:
    # `uvicorn pazira_api.main:app` builds the app lazily, so importing this module needs no env.
    if name == "app":
        return create_app()
    raise AttributeError(name)
