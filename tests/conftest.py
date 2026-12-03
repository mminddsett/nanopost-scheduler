"""Tests run against a real Postgres (TEST_DATABASE_URL), in a throwaway schema.

    TEST_DATABASE_URL=postgresql+asyncpg://postgres@localhost:5432/scheduler_test pytest
"""
import os

import pytest

TEST_DB = os.environ.get("TEST_DATABASE_URL")
if not TEST_DB:
    pytest.skip("TEST_DATABASE_URL not set", allow_module_level=True)

os.environ["DATABASE_URL"] = TEST_DB
os.environ["DB_SCHEMA"] = "scheduler_test"
os.environ["SCHEDULER_JWT_SECRET"] = "test-secret-" + "x" * 40
os.environ["DEBUG"] = "false"

import asyncpg  # noqa: E402
import httpx  # noqa: E402

from scheduler.cli import create_user  # noqa: E402
from scheduler.main import app  # noqa: E402
from scheduler.migrate import _dsn, run_migrations  # noqa: E402
from scheduler.security import login_limiter  # noqa: E402

PASSWORD = "correct-horse-battery"


async def _sql(statement: str) -> None:
    conn = await asyncpg.connect(_dsn(TEST_DB))
    try:
        await conn.execute(statement)
    finally:
        await conn.close()


@pytest.fixture(scope="session", autouse=True)
async def fresh_schema():
    await _sql("DROP SCHEMA IF EXISTS scheduler_test CASCADE")
    await run_migrations()
    yield
    await _sql("DROP SCHEMA IF EXISTS scheduler_test CASCADE")


@pytest.fixture(autouse=True)
async def clean_tables():
    await _sql("TRUNCATE scheduler_test.devices, scheduler_test.users CASCADE")
    login_limiter.reset()
    yield


@pytest.fixture
async def client():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest.fixture
async def emin():
    return await create_user("Emin", "Emin@Example.com", "1F6FEB", PASSWORD)
