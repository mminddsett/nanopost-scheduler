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
