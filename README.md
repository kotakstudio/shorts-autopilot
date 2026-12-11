# Shorts Autopilot

**Schedule and upload YouTube Shorts from folders, and let a queue wait out YouTube's daily upload limit for you.**

Built by [Kotak Studio](https://github.com/kotakstudio) and used every day to run three YouTube Shorts channels.

- **One folder = one video.** Drop in an `.mp4`, a `meta.yaml` (title, description, tags, publish date) and an optional `thumbnail.jpg`.
- **Scheduled publishing** in *your* timezone. Videos upload as private and go public at the time you set.
- **A queue that never gives up.** When YouTube says `uploadLimitExceeded`, the queue sleeps until tomorrow and carries on. Network drop? It retries every 15 minutes. Already uploaded? Skipped, never duplicated.
- **Many channels.** Name each channel in `config.yaml` and pick it with `--account`.
- **Your keys stay yours.** Logins are stored in `~/.shorts-autopilot/`, never in your project folder.

## Quick start (about 30 minutes, most of it is the one-time Google setup)

1. **Install** (Python 3.10+):
   ```bash
   git clone https://github.com/kotakstudio/shorts-autopilot
   cd shorts-autopilot
   pip install .
   ```
2. **Create your Google OAuth client** and save it as `~/.shorts-autopilot/client_secret.json`.
   Step by step: [docs/OAUTH-SETUP.md](docs/OAUTH-SETUP.md).
3. **Configure**: copy `examples/config.example.yaml` to `config.yaml` and set your timezone.
4. **Log in** (opens your browser; pick the channel):
   ```bash
   autopilot login --account main
   ```
5. **Prepare a video folder** (see `examples/sample-video/meta.yaml`) and check it without uploading:
   ```bash
   autopilot upload my-video --account main --dry-run
   ```
6. **Upload** it, or put many folders in a queue:
   ```bash
   autopilot upload my-video --account main
   autopilot queue queue.yaml
   ```

> **Windows note:** if Windows (Smart App Control) blocks `autopilot.exe`, run every command as
> `python -m shorts_autopilot …` instead, e.g. `python -m shorts_autopilot login --account main`.

## The `meta.yaml` file

```yaml
title: Why does bread go stale in the fridge?
description: |
  Cold air speeds up starch crystallization. #shorts
tags: [shorts, science]
publish_date: 2030-01-05            # at default_publish_time in your config timezone
# publish_at: 2030-01-05T19:00:00-05:00   # or an exact time WITH a timezone offset
```

Checked before anything is sent: titles over 100 characters or containing `<` `>`, times without a timezone, and publish times in the past are refused with a clear message.

## Running the queue every day

The queue keeps running and sleeps through daily limits. To restart it automatically after a reboot, schedule `autopilot queue /path/to/queue.yaml` once a day (Windows Task Scheduler or `cron`). Only one queue runs at a time, so a second start simply exits.

## Honest limits

- YouTube's API gives each Google Cloud project **10,000 quota units a day**; one upload costs about **1,600**, so roughly **6 uploads a day** per project. YouTube also limits uploads per channel per day. The queue handles both by waiting until tomorrow.
- **Custom thumbnails need a phone-verified channel** (youtube.com/verify). If a thumbnail is refused, the video still uploads; re-run with `--thumbnail-only` after verifying.
- Leave your Google OAuth app in **"In production"** mode, or Google expires your login every 7 days.

## Shorts Autopilot PRO

Everything here, plus: a channel checker (scheduled/private/public, flags Shorts over 60 s), analytics reports, a big-question thumbnail generator, safe replacement of scheduled videos, posting a first comment on your own videos (ready to pin in Studio), a ready-made **Claude Code studio kit** (manager, scriptwriter and fact-checker agents plus a zero-mistake pre-upload checklist) and the complete setup guide.
→ **[Get PRO on Gumroad ($39)](https://kotakstudio.gumroad.com/l/shorts-autopilot-pro)**

## License

MIT © 2026 Kotak Studio. Not affiliated with YouTube or Google.
