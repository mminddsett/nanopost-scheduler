# nanopost-scheduler: plan

Status: **design agreed, not built**. Open questions are listed at the end.

Decisions (2026-12-04): own accounts for the team only · missed videos go back into the pool, never auto-skipped ·
posting times are set per time zone, reminders follow the phone's time zone · subdomain · login screen in the app.

## 1. What it does

1. **Import:** picks up new videos + captions that Omnisense saved in R2.
2. **Assign:** puts each video into a posting slot and decides whose turn it is (balanced per month).
3. **Serve the app:** the iOS app shows each person their videos, reminds them, and records
   where each video was shared (Instagram, TikTok, Facebook, YouTube Shorts…).
4. **Report:** monthly / yearly numbers and an Excel export.

People post **by hand** from their phones. This service never publishes anything itself.

## 2. Ground rules

- **Fully separate from NanoPost.** Own repo, own process, own systemd units. NanoPost-Prod is not touched.
- **Same Supabase database, separate Postgres schema `scheduler`.** Our tables can never collide with
  NanoPost's (`users`, `posts`… already exist there). We never read or write NanoPost tables.
- **Own accounts, team only.** No sign-up endpoint. Accounts are created from the command line.
- **A shared video never comes back** (section 6). This is the most important rule.
- **Everything is idempotent.** Jobs can run twice, crash or overlap without creating duplicates.

## 3. Stack

| Part | Choice | Why |
|---|---|---|
| API | FastAPI + Uvicorn (1 worker) | same as NanoPost, we know it |
| DB | SQLAlchemy 2 async + asyncpg → Supabase pooler (port 6543) | must reuse NanoPost's pooler settings: `NullPool`, `statement_cache_size=0`, `prepared_statement_cache_size=0`, unique prepared statement names, `jit=off` |
| Schema changes | plain SQL files in `migrations/` applied by a small runner at startup (`CREATE … IF NOT EXISTS`) | simple, explicit, no Alembic drift |
| Background jobs | one small **worker** process (asyncio loop) running the importer + assigner on intervals | no Celery/Redis needed for two jobs |
| Storage | `boto3` S3 client with the R2 endpoint | R2 is S3-compatible |
| Excel | `openpyxl` | real `.xlsx` |
| Auth | passwords: `bcrypt`; tokens: JWT (HS256) with **its own** `SCHEDULER_JWT_SECRET` | independent of NanoPost |
| Config | `pydantic-settings`, `.env` | |

Processes on the VPS:

```
nanopost-scheduler-api.service      uvicorn scheduler.main:app --port 8010 --workers 1
nanopost-scheduler-worker.service   python -m scheduler.worker
```

Exposed through the existing nginx on a **subdomain**, e.g. `https://scheduler.nanopost.xyz` → `127.0.0.1:8010`
(exact name to confirm).

## 4. Omnisense → R2 contract

Bucket layout:

```
incoming/<id>.mp4      the video
incoming/<id>.json     {"title": "...", "caption": "...", "hashtags": ["..."], "created_at": "..."}
shared/YYYY-MM/<id>.*  moved here by the scheduler after the video is shared
skipped/<id>.*         moved here when a video is skipped
```

- The `.json` is uploaded **after** the `.mp4`. It is the "upload finished" signal.
- A video without its `.json` is ignored until the `.json` appears.
- If Omnisense can't follow this exactly, the importer adapts to whatever it already produces.

## 5. Data model (schema `scheduler`)

```
users        id, name, email UNIQUE, password_hash, color_hex, is_active, created_at
devices      id, user_id, name, token_id UNIQUE, created_at, last_seen_at, revoked_at
videos       id, r2_key UNIQUE, content_hash UNIQUE, size_bytes, duration_sec,
             title, caption, hashtags JSONB, source ('omnisense'), status, imported_at
             status: new | assigned | shared | skipped
slots        id, weekday (0=Mon…6=Sun), local_time ('18:00'), timezone (IANA, e.g. 'America/New_York'),
             label (e.g. 'US evening'), is_active
posts        id, video_id, slot_at (UTC), slot_timezone, assignee_id, status, shared_at,
             assigned_at, updated_at
             status: scheduled | shared | skipped | missed
             UNIQUE (video_id) WHERE status IN ('scheduled','shared')   -- partial index
post_shares  id, post_id, platform, post_url, views, likes, stats_updated_at
             UNIQUE (post_id, platform) · one row per platform
events       id, at, user_id, post_id, action, detail JSONB      (audit log)
```

The partial unique index means a video can have only **one active post** (scheduled or shared) at a time.
A missed post stays in the table as history (it counts as "missed" in the report) and the video gets a new post later.

## 6. No duplicates, no repeats

| Risk | Protection |
|---|---|
| Same file imported twice | `videos.r2_key UNIQUE` + `INSERT … ON CONFLICT DO NOTHING` |
| Omnisense re-uploads the same video with a new name | `videos.content_hash UNIQUE` (SHA-256 of the file) |
| A video assigned to two slots | partial unique index on `posts.video_id` for active posts |
| Two jobs running at once | Postgres advisory lock per job (`pg_try_advisory_lock`) |
| Shared video shown again | `shared` / `skipped` are final; the API only returns `scheduled` posts as to-do |
| DB lost or reset | shared videos are moved to `shared/YYYY-MM/` in R2; the importer only scans `incoming/` |

## 7. Jobs (worker process)

**Importer (every 5 min)**
1. List `incoming/*.json` in R2.
2. Skip keys already in `videos`.
3. For each new pair: read the JSON, stream the `.mp4` once to compute SHA-256 + size, insert the `videos` row (`new`).
   A hash conflict marks the R2 file as a duplicate and logs it.

**Assigner (every 10 min)**
1. Build the slot times for the next 7 days from `slots` (Europe/Warsaw → UTC).
2. For each slot with no post: take the **oldest `new` video** (first in, first out).
3. Pick the person:
   1. fewest posts this month (`scheduled` + `shared`),
   2. tie → not the person who got the previous slot,
   3. still tied → alphabetical.
4. Insert the `posts` row (`scheduled`) and set the video to `assigned`, in one transaction.

Videos that came back from a missed post are taken **before** fresh ones (they are the oldest), so they get the next free slot.

Same rule as `TurnAssigner.swift` in the app. Example: 6 videos in a month → 3 Emin, 3 Huseyn.

**Missed check (every 10 min)**: a `scheduled` post more than N hours past its slot (default 6 h) becomes `missed`,
and its video goes **back into the pool** (`videos.status = new`). A video is **never skipped automatically**;
only a person can skip it from the app.

## 7b. Time zones

- Each slot is defined in the time zone of the **audience** we post for, e.g. `18:00 America/New_York`
  or `18:00 Europe/Warsaw`. Several slots in different zones can exist side by side.
- The scheduler converts every slot to an exact UTC moment (`zoneinfo`, so daylight saving is handled)
  and stores `slot_at` in UTC plus the slot's `slot_timezone`.
- The phone shows and reminds in **its own time zone**, whatever it is set to. Example: slot
  `18:00 America/New_York` → Emin's phone in Baku reminds at 03:00 (next day), Huseyn's in Warsaw at 00:00.
- The app shows both: "18:00 New York · 03:00 your time", so it is clear which audience the time is for.
- "This month" for the turn balance is counted in the slot's time zone.

## 8. API (`/api/v1`)

Auth: `Authorization: Bearer <token>`. JSON in snake_case, ISO-8601 UTC dates.
These match what the app's `APIPostService.swift` already calls.

| Method | Path | Purpose |
|---|---|---|
| POST | `/auth/login` | `{email, password, device_name}` → device token (long-lived JWT) |
| GET | `/mobile/people` | `id, name, color_hex` |
| GET | `/mobile/posts?from=&to=` | posts in range, each with `slot_timezone` and a **presigned R2 `video_url`** (valid ~1 h) |
| POST | `/mobile/posts/{id}/shared` | `{shares: [{platform, post_url}], shared_at}` → `shared`, moves the R2 file |
| POST | `/mobile/posts/{id}/reassign` | `{person_id}` |
| POST | `/mobile/posts/{id}/skip` | → `skipped` |
| POST | `/mobile/posts/{id}/stats` | `{platform, views, likes}` |
| GET | `/reports/export?period=2026-12` or `?period=2026` | `.xlsx` |
| GET | `/health` | for monitoring |

## 9. Accounts and app login

- No sign-up. Accounts are created on the server:
  `python -m scheduler.cli create-user --name Emin --email … --color 1F6FEB`
- The app has a simple **login screen** (email + password) → `/auth/login` → token saved in the iPhone Keychain.
  No QR pairing.
- Tokens are JWTs with a `token_id` that is checked against `devices`, so a lost phone can be revoked
  (`cli revoke-device`).

## 10. Report (`.xlsx`)

Sheets: **Summary** (videos shared, platform posts, missed, by person), **By platform**, **All posts**
(date, who, platforms, links, views, likes), **Missed / skipped**.

## 11. Build phases

1. Skeleton: config, DB connection (pooler settings), migrations runner, `/health`, CLI create-user.
2. Accounts + `/auth/login` + device tokens.
3. Tables + seed command with fake videos → `/mobile/*` API → the app works against real data.
4. Assigner + missed check (worker).
5. R2 importer + presigned URLs + moving shared files.
6. Excel export.
7. systemd units + nginx route + deploy script.

Each phase is a separate PR. Nothing goes to the VPS until phase 7.

## 12. Open questions

- R2: bucket name + API token. **Still being set up.**
- Omnisense: output format (`incoming/<id>.mp4` + `<id>.json`?). **Still being set up.**
- Which slots and time zones to start with (e.g. 18:00 Europe/Warsaw, 18:00 America/New_York?).
- Exact subdomain name.
- How many hours after the slot a post counts as missed (default 6 h).

## 13. Changes needed in the iOS app

- Login screen (email + password) instead of pasting a token.
- Show the slot time zone next to the local time ("18:00 New York · 03:00 your time").
- Missed posts: offer "Mark as shared" only while still scheduled; after the missed check the video comes back as a new post.
