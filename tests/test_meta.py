import datetime as dt
import os
import shutil
import pytest
from shorts_autopilot.config import Config, AccountCfg
from shorts_autopilot.meta import read_video, MetaError

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLE = os.path.join(ROOT, "examples", "sample-video")


def cfg(tz="UTC"):
    return Config(accounts={"main": AccountCfg()}, timezone=tz, default_publish_time="19:00")


def folder(tmp_path, meta, mp4=True, thumb=False):
    d = tmp_path / "v"
    d.mkdir()
    (d / "meta.yaml").write_text(meta, encoding="utf-8")
    if mp4:
        (d / "clip.mp4").write_bytes(b"x")
    if thumb:
        (d / "thumbnail.jpg").write_bytes(b"x")
    return str(d)


def test_reads_sample(tmp_path):
    d = tmp_path / "s"
    shutil.copytree(SAMPLE, d)
    (d / "final.mp4").write_bytes(b"x")
    job = read_video(str(d), cfg(), "main")
    assert job.title == "Why does bread go stale in the fridge?"
    assert job.tags == ["shorts", "science", "food"]
    assert job.video_path.endswith("final.mp4")
    assert job.thumbnail_path is None


def test_publish_date_uses_default_time_and_tz(tmp_path):
    job = read_video(folder(tmp_path, "title: t\npublish_date: 2030-01-05\n"), cfg("Asia/Jakarta"), "main")
    assert job.publish_at.isoformat() == "2030-01-05T19:00:00+07:00"


def test_naive_publish_at_rejected(tmp_path):
    with pytest.raises(MetaError, match="timezone"):
        read_video(folder(tmp_path, "title: t\npublish_at: '2030-01-05T19:00'\n"), cfg(), "main")


def test_past_publish_at_rejected(tmp_path):
    with pytest.raises(MetaError, match="past"):
        read_video(folder(tmp_path, "title: t\npublish_at: '2020-01-05T19:00:00+00:00'\n"), cfg(), "main")


def test_title_over_100_rejected(tmp_path):
    with pytest.raises(MetaError, match="100"):
        read_video(folder(tmp_path, "title: " + "a" * 101 + "\n"), cfg(), "main")


def test_title_angle_brackets_rejected(tmp_path):
    with pytest.raises(MetaError, match="<"):
        read_video(folder(tmp_path, "title: 'a <b>'\n"), cfg(), "main")


def test_missing_mp4_rejected(tmp_path):
    with pytest.raises(MetaError, match="mp4"):
        read_video(folder(tmp_path, "title: t\n", mp4=False), cfg(), "main")


def test_missing_title_rejected(tmp_path):
    with pytest.raises(MetaError, match="title"):
        read_video(folder(tmp_path, "description: d\n"), cfg(), "main")


def test_publish_at_forces_private(tmp_path):
    c = cfg()
    c.accounts["main"].default_privacy = "public"
    job = read_video(folder(tmp_path, "title: t\npublish_date: 2030-01-05\n"), c, "main")
    assert job.privacy == "private"


def test_unscheduled_uses_account_privacy(tmp_path):
    c = cfg()
    c.accounts["main"].default_privacy = "unlisted"
    job = read_video(folder(tmp_path, "title: t\n"), c, "main")
    assert (job.privacy, job.publish_at) == ("unlisted", None)


def test_thumbnail_found(tmp_path):
    job = read_video(folder(tmp_path, "title: t\n", thumb=True), cfg(), "main")
    assert job.thumbnail_path.endswith("thumbnail.jpg")


def test_newest_mp4_wins(tmp_path):
    d = folder(tmp_path, "title: t\n")
    newer = os.path.join(d, "v2.mp4")
    open(newer, "wb").write(b"y")
    old = os.path.join(d, "clip.mp4")
    os.utime(old, (1, 1))
    assert read_video(d, cfg(), "main").video_path == newer


def test_unquoted_publish_at_with_offset(tmp_path):
    job = read_video(folder(tmp_path, "title: t\npublish_at: 2030-01-05T19:00:00-05:00\n"), cfg(), "main")
    assert job.publish_at == dt.datetime(2030, 1, 6, 0, 0, tzinfo=dt.timezone.utc)


def test_unquoted_naive_publish_at_rejected(tmp_path):
    with pytest.raises(MetaError, match="timezone"):
        read_video(folder(tmp_path, "title: t\npublish_at: 2030-01-05T19:00:00\n"), cfg(), "main")
