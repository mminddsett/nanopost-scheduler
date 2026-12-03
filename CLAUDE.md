# CLAUDE.md

Guidance for working on this repo. Design: `docs/PLAN.md`.

## What this is

Standalone backend for the team's video posting turns (Omnisense → R2 → assign → iOS app).
It is **separate from NanoPost** (`mminddsett/NanoPost-Prod`): never import its code, never read or
write its tables. It only shares the Supabase project, in its own Postgres schema (`scheduler`).

## Commands

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
cp .env.example .env                                   # fill in DATABASE_URL + SCHEDULER_JWT_SECRET
.venv/bin/python -m scheduler.cli migrate
.venv/bin/uvicorn scheduler.main:app --port 8010 --workers 1
TEST_DATABASE_URL=postgresql+asyncpg://postgres@localhost:5432/scheduler_test .venv/bin/pytest
```

Tests need a real Postgres; they create and drop the `scheduler_test` schema.

## Rules that matter

- **Supabase transaction pooler (port 6543).** Keep the connect args in `scheduler/db.py`
  (`NullPool`, no statement cache, unique prepared statement names, `jit=off`).
  Session state does not survive between transactions, so:
  - always schema-qualify tables in raw SQL (`{schema}.users`); ORM models get the schema from `Base.metadata`;
  - use **`pg_advisory_xact_lock`** (transaction-scoped), never session advisory locks.
- **Schema changes = new numbered file** in `scheduler/migrations/` (`0002_….sql`). Never edit an applied file.
  Use `{schema}` as the schema placeholder and `IF NOT EXISTS` where possible. Migrations run at API startup
  and with `python -m scheduler.cli migrate`.
- **No sign-up endpoint.** Accounts are created with `scheduler.cli`. Passwords never go on the command line.
- **Own JWT secret** (`SCHEDULER_JWT_SECRET`), not NanoPost's. Tokens carry `tid` = devices.id and are
  checked against `devices` on every request, so revoking a device works immediately.
- **One API worker** (`--workers 1`): the login rate limiter is in-memory.
- A shared video must never come back. See `docs/PLAN.md` section 6 before touching import/assign logic.
