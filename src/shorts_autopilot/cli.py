"""`autopilot` command line."""
from __future__ import annotations

import argparse
import importlib
import json
import os
import sys

from . import __version__
from .auth import AuthError, get_youtube, login
from .config import ConfigError, load_config
from .meta import THUMB_NAMES, MetaError, read_video
from .queue import run_queue
from .uploader import QuotaExceeded, set_thumbnail, upload

PRO_MODULES = ("channel_check", "analytics", "thumbnail", "replace", "comment")
USER_ERRORS = (ConfigError, MetaError, AuthError, QuotaExceeded, FileExistsError, FileNotFoundError, ValueError)


def _summary(job, account):
    when = job.publish_at.isoformat() if job.publish_at else "not scheduled"
    return (f"  account:   {account}\n  title:     {job.title}\n  video:     {os.path.basename(job.video_path)}\n"
            f"  privacy:   {job.privacy}\n  publish:   {when}\n"
            f"  thumbnail: {os.path.basename(job.thumbnail_path) if job.thumbnail_path else '-'}")


def cmd_login(a, cfg):
    cfg.account(a.account)
    print(f"Logged in. Account '{a.account}' uploads to channel: {login(cfg, a.account)}")
    return 0


def cmd_upload(a, cfg):
    acc = cfg.account(a.account)
    if a.thumbnail_only:
        rec = os.path.join(a.folder, "youtube.json")
        vid = json.load(open(rec, encoding="utf-8"))["id"]
        thumb = next((os.path.join(a.folder, n) for n in THUMB_NAMES if os.path.isfile(os.path.join(a.folder, n))), None)
        if not thumb:
            raise FileNotFoundError(f"{a.folder}: no thumbnail.jpg/png")
        ok, err = set_thumbnail(get_youtube(cfg, a.account), vid, thumb)
        print("Thumbnail set." if ok else f"Thumbnail failed: {err}")
        return 0 if ok else 1
    job = read_video(a.folder, cfg, a.account)
    print(_summary(job, a.account))
    if a.dry_run:
        upload(None, job, acc, account=a.account, dry_run=True)
        print("Dry run: nothing was uploaded.")
        return 0
    if not a.yes and input("Upload now? [y/N] ").strip().lower() not in ("y", "yes"):
        print("Cancelled.")
        return 1
    r = upload(get_youtube(cfg, a.account), job, acc, account=a.account)
    print(f"Uploaded: {r.url}")
    if job.thumbnail_path and not r.thumbnail_ok:
        print(f"Thumbnail not set: {r.thumbnail_error}")
    return 0


def cmd_queue(a, cfg):
    left = run_queue(a.queue, cfg, lambda acc: get_youtube(cfg, acc), dry_run=a.dry_run)
    print("Queue finished." if not left else f"Queue stopped; {len(left)} item(s) left.")
    return 0 if not left else 1


def build_parser():
    p = argparse.ArgumentParser(prog="autopilot", description="Shorts Autopilot by Kotak Studio")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    p.add_argument("--config", default="config.yaml", help="path to config.yaml (default: ./config.yaml)")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("login", help="connect an account to a YouTube channel (opens your browser)")
    s.add_argument("--account", required=True)
    s.set_defaults(func=cmd_login)

    s = sub.add_parser("upload", help="upload one video folder (meta.yaml + .mp4 + thumbnail)")
    s.add_argument("folder")
    s.add_argument("--account", required=True)
    s.add_argument("--dry-run", action="store_true", help="check everything, upload nothing")
    s.add_argument("--yes", action="store_true", help="do not ask for confirmation")
    s.add_argument("--thumbnail-only", action="store_true", help="only (re)set the thumbnail of an uploaded folder")
    s.set_defaults(func=cmd_upload)

    s = sub.add_parser("queue", help="run an upload queue; waits out YouTube's daily limit")
    s.add_argument("queue", help="queue.yaml")
    s.add_argument("--dry-run", action="store_true")
    s.set_defaults(func=cmd_queue)

    for name in PRO_MODULES:  # PRO commands appear only when their module ships
        try:
            importlib.import_module(f".{name}", __package__).register(sub)
        except ImportError:
            pass
    return p


def main(argv=None) -> int:
    a = build_parser().parse_args(argv)
    try:
        cfg = load_config(a.config)
        return a.func(a, cfg)
    except USER_ERRORS as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("interrupted", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
