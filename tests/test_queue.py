import datetime as dt
import os
import socket
import pytest
from shorts_autopilot.config import Config, AccountCfg
from shorts_autopilot.meta import MetaError
from shorts_autopilot.queue import decide, load_queue, run_queue, NetworkError
from shorts_autopilot.uploader import QuotaExceeded, UploadResult

UTC = dt.timezone.utc


class Clock:
    def __init__(self, start):
        self.t = start
        self.slept = 0.0

    def now(self):
        return self.t

    def sleep(self, s):
        self.slept += s
        self.t += dt.timedelta(seconds=s)


def make_queue(tmp_path, names):
    for n in names:
        (tmp_path / n).mkdir()
    body = "items:\n" + "".join(f"  - folder: {n}\n    account: main\n" for n in names)
    q = tmp_path / "queue.yaml"
    q.write_text(body, encoding="utf-8")
    return str(q)


def cfg():
    return Config(accounts={"main": AccountCfg()}, timezone="UTC", queue_resume_time="12:00")


def runner(outcomes):
    """outcomes: list of exceptions/None consumed per upload call."""
    calls = []

    def upload_fn(youtube, job, acc, account, dry_run=False):
        calls.append(job)
        o = outcomes.pop(0)
        if o is not None:
            raise o
        return UploadResult(video_id="v", url="u", thumbnail_ok=True)

    def read_fn(folder, cfg, account):
        return folder
    return calls, upload_fn, read_fn


@pytest.mark.parametrize("err,fails,action", [
    (None, 0, "done"),
    (QuotaExceeded("x"), 0, "wait_tomorrow"),
    (NetworkError("x"), 3, "retry_15min"),
    (NetworkError("x"), 48, "stop"),
    (MetaError("x"), 0, "skip"),
    (RuntimeError("x"), 0, "stop"),
    (FileExistsError("x"), 0, "done"),
])
def test_decide_table(err, fails, action):
    assert decide(err, fails) == action


def test_load_queue_resolves_relative_folders(tmp_path):
    q = make_queue(tmp_path, ["a"])
    items = load_queue(q)
    assert items[0].folder == os.path.join(str(tmp_path), "a") and items[0].account == "main"
    assert items[0].key == "main:" + os.path.join(str(tmp_path), "a")


def test_runs_all_and_records_done(tmp_path):
    q = make_queue(tmp_path, ["a", "b"])
    calls, up, rd = runner([None, None])
    c = Clock(dt.datetime(2030, 1, 1, 9, tzinfo=UTC))
    left = run_queue(q, cfg(), lambda acc: object(), now=c.now, sleep=c.sleep, upload_fn=up, read_fn=rd, lock_port=0)
    assert left == [] and len(calls) == 2
    assert open(q + ".done").read().split() == [i.key for i in load_queue(q)]


def test_done_items_not_reuploaded(tmp_path):
    q = make_queue(tmp_path, ["a", "b"])
    open(q + ".done", "w").write(load_queue(q)[0].key + "\n")
    calls, up, rd = runner([None])
    c = Clock(dt.datetime(2030, 1, 1, 9, tzinfo=UTC))
    run_queue(q, cfg(), lambda acc: object(), now=c.now, sleep=c.sleep, upload_fn=up, read_fn=rd, lock_port=0)
    assert calls == [os.path.join(str(tmp_path), "b")]


def test_quota_waits_until_resume_time_next_day(tmp_path):
    q = make_queue(tmp_path, ["a"])
    calls, up, rd = runner([QuotaExceeded("limit"), None])
    c = Clock(dt.datetime(2030, 1, 1, 15, 30, tzinfo=UTC))
    run_queue(q, cfg(), lambda acc: object(), now=c.now, sleep=c.sleep, upload_fn=up, read_fn=rd, lock_port=0)
    assert len(calls) == 2
    assert c.t >= dt.datetime(2030, 1, 2, 12, 0, tzinfo=UTC)
    assert c.t < dt.datetime(2030, 1, 2, 12, 10, tzinfo=UTC)


def test_meta_error_skips_and_continues(tmp_path):
    q = make_queue(tmp_path, ["a", "b"])
    calls, up, rd = runner([MetaError("bad title"), None])
    c = Clock(dt.datetime(2030, 1, 1, 9, tzinfo=UTC))
    left = run_queue(q, cfg(), lambda acc: object(), now=c.now, sleep=c.sleep, upload_fn=up, read_fn=rd, lock_port=0)
    assert left == [] and len(calls) == 2
    assert open(q + ".done").read().split() == [load_queue(q)[1].key]


def test_unknown_error_stops(tmp_path):
    q = make_queue(tmp_path, ["a", "b"])
    calls, up, rd = runner([RuntimeError("boom")])
    c = Clock(dt.datetime(2030, 1, 1, 9, tzinfo=UTC))
    left = run_queue(q, cfg(), lambda acc: object(), now=c.now, sleep=c.sleep, upload_fn=up, read_fn=rd, lock_port=0)
    assert len(left) == 2 and len(calls) == 1


def test_network_retries_then_succeeds(tmp_path):
    q = make_queue(tmp_path, ["a"])
    calls, up, rd = runner([NetworkError("dns"), NetworkError("dns"), None])
    c = Clock(dt.datetime(2030, 1, 1, 9, tzinfo=UTC))
    left = run_queue(q, cfg(), lambda acc: object(), now=c.now, sleep=c.sleep, upload_fn=up, read_fn=rd, lock_port=0)
    assert left == [] and c.slept == 2 * 900


def test_second_instance_exits(tmp_path):
    q = make_queue(tmp_path, ["a"])
    holder = socket.socket()
    holder.bind(("127.0.0.1", 0))
    port = holder.getsockname()[1]
    try:
        calls, up, rd = runner([None])
        c = Clock(dt.datetime(2030, 1, 1, 9, tzinfo=UTC))
        left = run_queue(q, cfg(), lambda acc: object(), now=c.now, sleep=c.sleep, upload_fn=up, read_fn=rd, lock_port=port)
        assert calls == [] and len(left) == 1
    finally:
        holder.close()
