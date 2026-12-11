import datetime as dt
import json
import os
import pytest
from shorts_autopilot.config import AccountCfg
from shorts_autopilot.meta import VideoJob
from shorts_autopilot.uploader import build_body, upload, QuotaExceeded
from fakes import FakeYouTube, http_error

TZ7 = dt.timezone(dt.timedelta(hours=7))


def job(tmp_path, publish=True, thumb=True):
    v = tmp_path / "clip.mp4"
    v.write_bytes(b"0" * 10)
    t = tmp_path / "thumbnail.jpg"
    t.write_bytes(b"x")
    return VideoJob(folder=str(tmp_path), video_path=str(v), title="Title", description="Desc", tags=["a"],
                    publish_at=dt.datetime(2030, 1, 5, 19, 0, tzinfo=TZ7) if publish else None,
                    thumbnail_path=str(t) if thumb else None, privacy="private")


def test_body_scheduled(tmp_path):
    acc = AccountCfg(language="en", category_id="27", made_for_kids=False)
    b = build_body(job(tmp_path), acc)
    assert b["snippet"] == {"title": "Title", "description": "Desc", "tags": ["a"], "categoryId": "27",
                            "defaultLanguage": "en", "defaultAudioLanguage": "en"}
    assert b["status"]["privacyStatus"] == "private"
    assert b["status"]["publishAt"] == "2030-01-05T19:00:00+07:00"
    assert b["status"]["selfDeclaredMadeForKids"] is False


def test_body_unscheduled_has_no_publish_at(tmp_path):
    b = build_body(job(tmp_path, publish=False), AccountCfg())
    assert "publishAt" not in b["status"]


def test_dry_run_makes_no_calls(tmp_path):
    yt = FakeYouTube()
    r = upload(yt, job(tmp_path), AccountCfg(), account="main", dry_run=True)
    assert yt.calls == [] and r.video_id is None
    assert not os.path.exists(tmp_path / "youtube.json")


def test_upload_writes_youtube_json(tmp_path):
    yt = FakeYouTube()
    r = upload(yt, job(tmp_path), AccountCfg(), account="main")
    assert r.video_id == "vid123" and r.url == "https://youtube.com/shorts/vid123" and r.thumbnail_ok
    data = json.load(open(tmp_path / "youtube.json"))
    assert data["id"] == "vid123" and data["account"] == "main" and "uploaded_at" in data
    assert yt.names() == ["videos.insert", "thumbnails.set"]


@pytest.mark.parametrize("reason", ["uploadLimitExceeded", "quotaExceeded"])
def test_upload_limit_raises_quota_exceeded(tmp_path, reason):
    yt = FakeYouTube()
    yt.errors["insert"] = http_error(403, reason)
    with pytest.raises(QuotaExceeded):
        upload(yt, job(tmp_path), AccountCfg(), account="main")
    assert not os.path.exists(tmp_path / "youtube.json")


def test_other_http_error_propagates(tmp_path):
    from googleapiclient.errors import HttpError
    yt = FakeYouTube()
    yt.errors["insert"] = http_error(400, "invalidTitle")
    with pytest.raises(HttpError):
        upload(yt, job(tmp_path), AccountCfg(), account="main")


def test_thumbnail_403_does_not_fail_upload(tmp_path):
    yt = FakeYouTube()
    yt.errors["thumbnail"] = http_error(403, "forbidden", "doesn't have permissions to upload and set custom video thumbnails")
    r = upload(yt, job(tmp_path), AccountCfg(), account="main")
    assert r.video_id == "vid123" and not r.thumbnail_ok
    assert "youtube.com/verify" in r.thumbnail_error


def test_already_uploaded_refused(tmp_path):
    (tmp_path / "youtube.json").write_text('{"id": "old"}')
    with pytest.raises(FileExistsError):
        upload(FakeYouTube(), job(tmp_path), AccountCfg(), account="main")
