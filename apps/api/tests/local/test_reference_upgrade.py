"""An upgrade of a previously seeded installation must not erase an actual review."""

import asyncio
import json
import secrets

import asyncpg
import pytest
from alembic import command

from pazira_api.catalog import DISCLAIMER_FA
from pazira_api.migrate import config

OLD = (
    "این قالب با بازبینی وکیل کار تهیه شده و جایگزین مشاوره‌ی حقوقی نیست؛ "
    "تصمیم استفاده با کارفرماست."
)


@pytest.mark.integration
def test_only_invented_attribution_is_removed(local_urls: tuple[str, str]) -> None:
    owner = local_urls[0].replace("+asyncpg", "")
    name = f"pazira_upgrade_{secrets.token_hex(4)}"
    url = f"{owner.rsplit('/', 1)[0]}/{name}"
    migration = config(url.replace("postgresql://", "postgresql+asyncpg://"))

    async def manage(sql: str) -> None:
        conn = await asyncpg.connect(owner)
        try:
            await conn.execute(sql)
        finally:
            await conn.close()

    async def seed() -> None:
        conn = await asyncpg.connect(url)
        try:
            async with conn.transaction():
                await conn.execute("SELECT set_config('app.bypass_rls', 'on', true)")
                for update, preserve in (
                    (
                        "UPDATE template_versions SET legal_review = $1::jsonb",
                        "UPDATE template_versions SET legal_review = $1::jsonb "
                        "WHERE id = (SELECT min(id) FROM template_versions)",
                    ),
                    (
                        "UPDATE letter_templates SET legal_review = $1::jsonb",
                        "UPDATE letter_templates SET legal_review = $1::jsonb "
                        "WHERE id = (SELECT min(id) FROM letter_templates)",
                    ),
                ):
                    await conn.execute(
                        update,
                        json.dumps({"reviewer": "وکیل کار همکار رسانا", "org": "Resana AI"}),
                    )
                    await conn.execute(preserve, json.dumps({"reviewer_id": "real-review"}))
                await conn.execute(
                    "UPDATE template_versions SET guidance = "
                    "jsonb_set(guidance, '{summary_fa}', to_jsonb($1::text))",
                    OLD,
                )
        finally:
            await conn.close()

    async def check() -> None:
        conn = await asyncpg.connect(url)
        try:
            async with conn.transaction():
                await conn.execute("SELECT set_config('app.bypass_rls', 'on', true)")
                for query in (
                    "SELECT legal_review FROM template_versions",
                    "SELECT legal_review FROM letter_templates",
                ):
                    values = await conn.fetch(query)
                    assert len(values) > 1
                    assert [json.loads(r[0]) for r in values if r[0] is not None] == [
                        {"reviewer_id": "real-review"}
                    ]
                summaries = await conn.fetch(
                    "SELECT guidance ->> 'summary_fa' FROM template_versions"
                )
                assert all(row[0] == DISCLAIMER_FA for row in summaries)
        finally:
            await conn.close()

    asyncio.run(manage(f"CREATE DATABASE {name}"))
    try:
        command.upgrade(migration, "0005")
        asyncio.run(seed())
        command.upgrade(migration, "0006")
        asyncio.run(check())
    finally:
        asyncio.run(manage(f"DROP DATABASE {name} WITH (FORCE)"))
