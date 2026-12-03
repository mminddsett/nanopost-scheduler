import asyncio

import asyncpg

from scheduler.migrate import _dsn, migration_files, run_migrations
from tests.conftest import TEST_DB


async def test_rerun_is_noop():
    assert await run_migrations() == []


async def test_concurrent_runs_do_not_conflict():
    results = await asyncio.gather(run_migrations(), run_migrations(), run_migrations())
    assert all(r == [] for r in results)


async def test_tables_live_only_in_own_schema():
    conn = await asyncpg.connect(_dsn(TEST_DB))
    try:
        rows = await conn.fetch(
            "SELECT table_schema, table_name FROM information_schema.tables "
            "WHERE table_name IN ('users', 'devices', 'schema_migrations')"
        )
        assert {(r["table_schema"], r["table_name"]) for r in rows} == {
            ("scheduler_test", "users"),
            ("scheduler_test", "devices"),
            ("scheduler_test", "schema_migrations"),
        }
        applied = [r["name"] for r in await conn.fetch("SELECT name FROM scheduler_test.schema_migrations ORDER BY name")]
        assert applied == [p.name for p in migration_files()]
    finally:
        await conn.close()
