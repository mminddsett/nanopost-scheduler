# nanopost-scheduler

Small standalone backend that decides **who posts which video, and when**.

```
Omnisense ──► Cloudflare R2 ──► nanopost-scheduler ──► NanoPost Mobile (iOS) ──► person posts by hand ──► marks platforms ──► report
(video + caption)   incoming/      import · assign · API        reminders · share
```

- Separate from NanoPost (`NanoPost-Prod`): own code, own process, own tables, own accounts.
  It cannot break the NanoPost SaaS.
- Users: just the team (Emin, Huseyn). No sign-up.
- iOS app: [`mminddsett/NanoPost-Mobile`](https://github.com/mminddsett/NanoPost-Mobile).

**Status:** planning. Nothing is built yet. See [`docs/PLAN.md`](docs/PLAN.md).

---

> **Moved (2026-12-04):** this work now lives in **NanoPost-Beta** as the **Posting** tab
> (`Huseyn-Gurbanli/NanoPost-Beta`, branch `feature/posting-tab`, see `docs/POSTING_PLAN.md`).
> This repo is kept as an archive; the tested login code from PR #1 was ported there.
