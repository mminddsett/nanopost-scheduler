"""Tiny SQL migration runner.

- Migrations are the numbered files in scheduler/migrations/*.sql, applied in order, once each.
- Everything runs in ONE transaction guarded by a transaction-scoped advisory lock, so two
  processes starting at the same time (API + worker) can't apply the same file twice, and a
  failing migration leaves the database untouched. (Session locks don't work through the
  Supabase transaction pooler.)
- Applied files are recorded in {schema}.schema_migrations.
"""
import asyncio
import logging
from pathlib import Path

import asyncpg

from scheduler.config import get_settings

log = logging.getLogger(__name__)

MIGRATIONS_DIR = Path(__file__).parent / "migrations"
# Arbitrary constant: "nanopost-scheduler migrations".
LOCK_KEY = 7_311_204_001


def _dsn(url: str) -> str:
    return url.replace("postgresql+asyncpg://", "postgresql://", 1)


def migration_files() -> list[Path]:
    return sorted(MIGRATIONS_DIR.glob("[0-9][0-9][0-9][0-9]_*.sql"))


async def run_migrations() -> list[str]:
    settings = get_settings()
    schema = settings.DB_SCHEMA
    conn = await asyncpg.connect(_dsn(settings.DATABASE_URL), statement_cache_size=0)
    applied_now: list[str] = []
    try:
        async with conn.transaction():
            await conn.execute(f"SELECT pg_advisory_xact_lock({LOCK_KEY})")
            await conn.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")
            await conn.execute(
                f"""CREATE TABLE IF NOT EXISTS {schema}.schema_migrations (
                        name TEXT PRIMARY KEY,
                        applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
                    )"""
            )
            done = {r["name"] for r in await conn.fetch(f"SELECT name FROM {schema}.schema_migrations")}
            for path in migration_files():
                if path.name in done:
                    continue
                sql = path.read_text().replace("{schema}", schema)
                await conn.execute(sql)  # no args → simple protocol, multiple statements allowed
                await conn.execute(f"INSERT INTO {schema}.schema_migrations (name) VALUES ($1)", path.name)
                applied_now.append(path.name)
                log.info("applied migration %s", path.name)
    finally:
        await conn.close()
    return applied_now


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print(asyncio.run(run_migrations()) or "up to date")
