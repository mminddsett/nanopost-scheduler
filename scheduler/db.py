"""Database engine and sessions.

Supabase transaction pooler (Supavisor, port 6543) rules, same as NanoPost-Prod:
  - NullPool: the pooler does the pooling, we don't keep connections.
  - No prepared-statement caching, and unique prepared statement names
    (a pooled backend may be shared with other clients).
  - jit=off.
  - Session state (SET search_path, session advisory locks) does NOT survive
    between transactions, so every table is schema-qualified and locks are
    transaction-scoped (pg_advisory_xact_lock).
"""
from collections.abc import AsyncIterator
from uuid import uuid4

from sqlalchemy import MetaData
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import NullPool

from scheduler.config import get_settings

ASYNCPG_CONNECT_ARGS = {
    "statement_cache_size": 0,
    "prepared_statement_cache_size": 0,
    "prepared_statement_name_func": lambda: f"__asyncpg_{uuid4()}__",
    "server_settings": {"jit": "off"},
}


class Base(DeclarativeBase):
    metadata = MetaData(schema=get_settings().DB_SCHEMA)


engine = create_async_engine(
    get_settings().DATABASE_URL,
    poolclass=NullPool,
    connect_args=ASYNCPG_CONNECT_ARGS,
)

SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def get_db() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        yield session
