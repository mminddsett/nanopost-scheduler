# nanopost-scheduler

Small standalone backend that decides **who posts which video, and when**.

```
Omnisense ──► Cloudflare R2 ──► nanopost-scheduler ──► NanoPost Mobile (iOS) ──► person posts by hand ──► marks platforms ──► report
(video + caption)   incoming/      import · assign · API        reminders · share
```

- Separate from NanoPost (`NanoPost-Prod`): own code, own process, own tables (schema `scheduler`), own accounts.
  It cannot break the NanoPost SaaS.
- Users: just the team (Emin, Huseyn). No sign-up.
- iOS app: [`mminddsett/NanoPost-Mobile`](https://github.com/mminddsett/NanoPost-Mobile).
- Design: [`docs/PLAN.md`](docs/PLAN.md).

## Status

| Phase | What | State |
|---|---|---|
| 1 | Skeleton, config, DB connection, migrations, accounts, login, `/health` | ✅ this branch |
| 2 | Tables for videos / slots / posts + mobile API with seed data | next |
| 3 | Assigner + missed check (worker) | |
| 4 | R2 importer + presigned URLs | waiting for R2 / Omnisense setup |
| 5 | Excel export | |
| 6 | systemd + nginx subdomain + deploy | |

## Run locally

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
cp .env.example .env            # DATABASE_URL + SCHEDULER_JWT_SECRET
.venv/bin/python -m scheduler.cli migrate
.venv/bin/python -m scheduler.cli create-user --name Emin --email you@example.com --color 1F6FEB
.venv/bin/uvicorn scheduler.main:app --port 8010 --workers 1
```

```bash
curl localhost:8010/health
curl -X POST localhost:8010/api/v1/auth/login -H 'content-type: application/json' \
     -d '{"email":"you@example.com","password":"…","device_name":"iPhone"}'
curl localhost:8010/api/v1/auth/me -H "Authorization: Bearer <token>"
```

## API so far

| Method | Path | |
|---|---|---|
| GET | `/health` | `{"status":"ok","database":"ok"}` or 503 |
| POST | `/api/v1/auth/login` | `{email, password, device_name}` → `{token, user}`; 401 wrong login, 429 too many attempts |
| GET | `/api/v1/auth/me` | current user |
| POST | `/api/v1/auth/logout` | revokes this phone's token |

## Accounts (server CLI)

```
python -m scheduler.cli create-user --name Huseyn --email … --color D9560B
python -m scheduler.cli set-password --email …
python -m scheduler.cli deactivate-user --email …   /  activate-user
python -m scheduler.cli list-users
python -m scheduler.cli list-devices
python -m scheduler.cli revoke-device --id <device-id>
```

## Tests

Need a real Postgres (they use a throwaway `scheduler_test` schema):

```bash
TEST_DATABASE_URL=postgresql+asyncpg://postgres@localhost:5432/scheduler_test .venv/bin/pytest
```
