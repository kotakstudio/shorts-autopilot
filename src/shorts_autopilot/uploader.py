"""Build the YouTube request, upload the video, set the thumbnail."""
from __future__ import annotations

import datetime as dt
import json
import os
from dataclasses import dataclass

from googleapiclient.errors import HttpError

from .config import AccountCfg
from .meta import VideoJob

QUOTA_REASONS = ("uploadLimitExceeded", "quotaExceeded", "dailyLimitExceeded")
CHUNK = 8 * 1024 * 1024


class QuotaExceeded(Exception):
    """YouTube's daily upload limit or API quota was hit; try again tomorrow."""


@dataclass
class UploadResult:
    video_id: str | None = None
    url: str | None = None
    thumbnail_ok: bool = False
    thumbnail_error: str | None = None


def error_reason(e: HttpError) -> str:
    try:
        return json.loads(e.content.decode("utf-8"))["error"]["errors"][0]["reason"]
    except Exception:
        return ""


def build_body(job: VideoJob, acc: AccountCfg) -> dict:
    status = {"privacyStatus": job.privacy, "selfDeclaredMadeForKids": acc.made_for_kids}
    if job.publish_at is not None:
        status["publishAt"] = job.publish_at.isoformat()
    return {
        "snippet": {"title": job.title, "description": job.description, "tags": job.tags,
                    "categoryId": acc.category_id, "defaultLanguage": acc.language,
                    "defaultAudioLanguage": acc.language},
        "status": status,
    }


def set_thumbnail(youtube, video_id: str, path: str) -> tuple[bool, str | None]:
    from googleapiclient.http import MediaFileUpload
    mime = "image/png" if path.lower().endswith(".png") else "image/jpeg"
    try:
        youtube.thumbnails().set(videoId=video_id, media_body=MediaFileUpload(path, mimetype=mime)).execute()
        return True, None
    except HttpError as e:
        msg = str(e)
        if e.resp.status == 403:
            msg = ("YouTube refused the custom thumbnail. Custom thumbnails need a phone-verified channel: "
                   "verify at youtube.com/verify, then run the upload command again with --thumbnail-only.")
        return False, msg


def upload(youtube, job: VideoJob, acc: AccountCfg, account: str, dry_run: bool = False) -> UploadResult:
    record = os.path.join(job.folder, "youtube.json")
    if os.path.exists(record):
        raise FileExistsError(f"{record} exists: this folder was already uploaded (delete youtube.json to upload again)")
    body = build_body(job, acc)
    if dry_run:
        return UploadResult()

    from googleapiclient.http import MediaFileUpload
    media = MediaFileUpload(job.video_path, mimetype="video/mp4", chunksize=CHUNK, resumable=True)
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    try:
        response = None
        while response is None:
            _, response = request.next_chunk()
    except HttpError as e:
        if error_reason(e) in QUOTA_REASONS:
            raise QuotaExceeded(f"YouTube limit reached ({error_reason(e)}); try again tomorrow") from e
        raise

    vid = response["id"]
    with open(record, "w", encoding="utf-8") as f:
        json.dump({"id": vid, "account": account,
                   "uploaded_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                   "publish_at": body["status"].get("publishAt")}, f, indent=1)
    result = UploadResult(video_id=vid, url=f"https://youtube.com/shorts/{vid}")
    if job.thumbnail_path:
        result.thumbnail_ok, result.thumbnail_error = set_thumbnail(youtube, vid, job.thumbnail_path)
    return result
