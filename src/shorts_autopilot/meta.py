"""Read one video folder: newest *.mp4 + meta.yaml + optional thumbnail."""
from __future__ import annotations

import datetime as dt
import glob
import os
from dataclasses import dataclass, field
from zoneinfo import ZoneInfo

import yaml

from .config import Config

THUMB_NAMES = ("thumbnail.jpg", "thumbnail.jpeg", "thumbnail.png")


class MetaError(Exception):
    """A video folder is incomplete or its meta.yaml is invalid."""


@dataclass
class VideoJob:
    folder: str
    video_path: str
    title: str
    description: str = ""
    tags: list = field(default_factory=list)
    publish_at: dt.datetime | None = None
    thumbnail_path: str | None = None
    privacy: str = "private"


def _publish_at(raw: dict, cfg: Config) -> dt.datetime | None:
    tz = ZoneInfo(cfg.timezone)
    if raw.get("publish_at") is not None:
        v = raw["publish_at"]
        if isinstance(v, str):
            try:
                v = dt.datetime.fromisoformat(v)
            except ValueError:
                raise MetaError(f"publish_at '{raw['publish_at']}' is not ISO 8601 (e.g. 2030-01-05T19:00:00-05:00)")
        if not isinstance(v, dt.datetime):
            raise MetaError("publish_at must be a date-time; use publish_date for a date only")
        if v.tzinfo is None:
            raise MetaError(f"publish_at '{raw['publish_at']}' has no timezone offset; add one (e.g. +07:00) "
                            "or use publish_date so config timezone is applied")
        return v
    if raw.get("publish_date") is not None:
        d = raw["publish_date"]
        if isinstance(d, str):
            try:
                d = dt.date.fromisoformat(d)
            except ValueError:
                raise MetaError(f"publish_date '{raw['publish_date']}' must be YYYY-MM-DD")
        h, m = map(int, cfg.default_publish_time.split(":"))
        return dt.datetime(d.year, d.month, d.day, h, m, tzinfo=tz)
    return None


def read_video(folder: str, cfg: Config, account: str, now: dt.datetime | None = None) -> VideoJob:
    acc = cfg.account(account)
    meta_path = os.path.join(folder, "meta.yaml")
    if not os.path.isfile(meta_path):
        raise MetaError(f"{folder}: meta.yaml not found")
    try:
        with open(meta_path, encoding="utf-8") as f:
            raw = yaml.safe_load(f) or {}
    except yaml.YAMLError as e:
        raise MetaError(f"{meta_path}: not valid YAML: {e}")

    videos = glob.glob(os.path.join(folder, "*.mp4"))
    if not videos:
        raise MetaError(f"{folder}: no .mp4 file found")
    video = max(videos, key=os.path.getmtime)

    title = str(raw.get("title") or "").strip()
    if not title:
        raise MetaError(f"{meta_path}: title is required")
    if len(title) > 100:
        raise MetaError(f"{meta_path}: title is {len(title)} characters; YouTube allows 100")
    if "<" in title or ">" in title:
        raise MetaError(f"{meta_path}: title may not contain < or > (YouTube rejects them)")
    description = str(raw.get("description") or "")
    if len(description.encode("utf-8")) > 5000:
        raise MetaError(f"{meta_path}: description is over 5000 bytes (YouTube limit)")
    tags = [str(t) for t in (raw.get("tags") or [])]

    publish_at = _publish_at(raw, cfg)
    if publish_at is not None:
        now = now or dt.datetime.now(dt.timezone.utc)
        if publish_at <= now:
            raise MetaError(f"{meta_path}: publish time {publish_at.isoformat()} is in the past")

    thumb = next((os.path.join(folder, n) for n in THUMB_NAMES if os.path.isfile(os.path.join(folder, n))), None)
    return VideoJob(
        folder=folder, video_path=video, title=title, description=description, tags=tags,
        publish_at=publish_at, thumbnail_path=thumb,
        privacy="private" if publish_at else acc.default_privacy,
    )
