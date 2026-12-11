"""Upload queue: runs top to bottom, waits out YouTube's daily limit, never uploads twice."""
from __future__ import annotations

import datetime as dt
import os
import socket
import time
from dataclasses import dataclass
from zoneinfo import ZoneInfo

import yaml

from .config import Config
from .meta import MetaError, read_video
from .uploader import QuotaExceeded, upload

NET_RETRY_SECONDS = 900
NET_MAX_RETRIES = 48
DEFAULT_LOCK_PORT = 47614


class NetworkError(Exception):
    """Connection/DNS/timeout problem; worth retrying later."""


def _is_network(e: BaseException) -> bool:
    if isinstance(e, (NetworkError, ConnectionError, TimeoutError, socket.gaierror, socket.timeout)):
        return True
    try:
        from google.auth.exceptions import TransportError
        if isinstance(e, TransportError):
            return True
    except ImportError:
        pass
    return type(e).__module__.startswith(("httplib2", "urllib3", "requests")) and "Error" in type(e).__name__


@dataclass
class QueueItem:
    folder: str
    account: str

    @property
    def key(self) -> str:
        return f"{self.account}:{self.folder}"


def load_queue(path: str) -> list[QueueItem]:
    with open(path, encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}
    base = os.path.dirname(os.path.abspath(path))
    items = []
    for n, it in enumerate(raw.get("items") or [], 1):
        if not isinstance(it, dict) or not it.get("folder") or not it.get("account"):
            raise ValueError(f"{path}: item {n} needs 'folder' and 'account'")
        items.append(QueueItem(os.path.normpath(os.path.join(base, str(it["folder"]))), str(it["account"])))
    return items


def decide(error: BaseException | None, net_failures: int) -> str:
    if error is None or isinstance(error, FileExistsError):
        return "done"
    if isinstance(error, QuotaExceeded):
        return "wait_tomorrow"
    if _is_network(error):
        return "retry_15min" if net_failures < NET_MAX_RETRIES else "stop"
    if isinstance(error, MetaError):
        return "skip"
    return "stop"


def next_resume(now: dt.datetime, cfg: Config) -> dt.datetime:
    tz = ZoneInfo(cfg.timezone)
    local = now.astimezone(tz)
    h, m = map(int, cfg.queue_resume_time.split(":"))
    return (local + dt.timedelta(days=1)).replace(hour=h, minute=m, second=0, microsecond=0)


def _sleep_until(target, now, sleep):
    while now() < target:
        sleep(min(300, max(1, (target - now()).total_seconds())))


def run_queue(path, cfg: Config, youtube_factory, now=None, sleep=time.sleep, lock_port=DEFAULT_LOCK_PORT,
              upload_fn=upload, read_fn=read_video, log=print, dry_run=False) -> list[str]:
    """Process the queue. Returns the keys still pending when it stops."""
    now = now or (lambda: dt.datetime.now(dt.timezone.utc))
    items = load_queue(path)
    done_path = path + ".done"
    done = set(open(done_path, encoding="utf-8").read().split()) if os.path.exists(done_path) else set()
    pending = [i for i in items if i.key not in done]

    lock = socket.socket()
    try:
        lock.bind(("127.0.0.1", lock_port))
    except OSError:
        log("queue already running; this instance exits")
        lock.close()
        return [i.key for i in pending]

    clients, net_failures = {}, 0
    try:
        while pending:
            item = pending[0]
            stamp = now().astimezone(ZoneInfo(cfg.timezone)).strftime("%Y-%m-%d %H:%M")
            err, result = None, None
            try:
                job = read_fn(item.folder, cfg, item.account)
                if item.account not in clients:
                    clients[item.account] = youtube_factory(item.account)
                result = upload_fn(clients[item.account], job, cfg.account(item.account), account=item.account,
                                   dry_run=dry_run)
            except Exception as e:  # classified by decide()
                err = e
            action = decide(err, net_failures)
            if action == "done":
                net_failures = 0
                if err is not None:
                    log(f"{stamp} ALREADY UPLOADED {item.folder}")
                else:
                    extra = "" if result is None or result.thumbnail_ok or not result.thumbnail_error \
                        else f" (thumbnail: {result.thumbnail_error})"
                    log(f"{stamp} OK {item.folder} {getattr(result, 'url', '') or ''}{extra}")
                if not dry_run:
                    with open(done_path, "a", encoding="utf-8") as f:
                        f.write(item.key + "\n")
                pending.pop(0)
            elif action == "skip":
                log(f"{stamp} SKIPPED {item.folder}: {err}")
                pending.pop(0)
            elif action == "wait_tomorrow":
                target = next_resume(now(), cfg)
                log(f"{stamp} daily limit reached; resuming {target.strftime('%Y-%m-%d %H:%M')}")
                _sleep_until(target, now, sleep)
            elif action == "retry_15min":
                net_failures += 1
                log(f"{stamp} network problem ({err}); retry {net_failures}/{NET_MAX_RETRIES} in 15 min")
                sleep(NET_RETRY_SECONDS)
            else:
                log(f"{stamp} STOPPED at {item.folder}: {err}")
                break
    finally:
        lock.close()
    return [i.key for i in pending]
