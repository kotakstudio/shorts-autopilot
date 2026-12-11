"""Offline stand-ins for google-api-python-client objects."""
import json

from googleapiclient.errors import HttpError


class FakeResp(dict):
    def __init__(self, status):
        super().__init__(status=str(status))
        self.status = status
        self.reason = "fake"


def http_error(status: int, reason: str, message: str = "error") -> HttpError:
    content = json.dumps({"error": {"code": status, "message": message,
                                    "errors": [{"reason": reason, "message": message}]}}).encode()
    return HttpError(FakeResp(status), content)


class _Req:
    def __init__(self, fn):
        self._fn = fn

    def execute(self, **_):
        return self._fn()

    def next_chunk(self, **_):
        return None, self._fn()


class FakeYouTube:
    """Records calls. Configure: channel_id, videos {id: {"channelId", "privacyStatus", ...}}, and errors
    {"insert"|"thumbnail"|"delete"|"comment": HttpError}."""

    def __init__(self, channel_id="UC_fake_channel", channel_title="My Channel"):
        self.channel_id, self.channel_title = channel_id, channel_title
        self.videos_db, self.errors, self.calls = {}, {}, []
        self.next_id = "vid123"

    def _maybe_raise(self, key):
        if key in self.errors:
            raise self.errors[key]

    # --- resources -------------------------------------------------------
    def channels(self):
        yt = self

        class C:
            def list(self, **kw):
                yt.calls.append(("channels.list", kw))
                return _Req(lambda: {"items": [{"id": yt.channel_id, "snippet": {"title": yt.channel_title},
                                               "contentDetails": {"relatedPlaylists": {"uploads": "UU_fake"}}}]})
        return C()

    def videos(self):
        yt = self

        class V:
            def insert(self, part=None, body=None, media_body=None, **kw):
                yt.calls.append(("videos.insert", body))

                def run():
                    yt._maybe_raise("insert")
                    vid = yt.next_id
                    yt.videos_db[vid] = {"channelId": yt.channel_id,
                                         "privacyStatus": body["status"]["privacyStatus"],
                                         "publishAt": body["status"].get("publishAt")}
                    return {"id": vid}
                return _Req(run)

            def list(self, part=None, id=None, **kw):
                yt.calls.append(("videos.list", id))
                items = []
                for i in (id or "").split(","):
                    v = yt.videos_db.get(i)
                    if v:
                        items.append({"id": i, "snippet": {"channelId": v["channelId"], "title": v.get("title", "")},
                                      "status": {"privacyStatus": v["privacyStatus"], "publishAt": v.get("publishAt")},
                                      "contentDetails": {"duration": v.get("duration", "PT30S")}})
                return _Req(lambda: {"items": items})

            def delete(self, id=None, **kw):
                yt.calls.append(("videos.delete", id))

                def run():
                    yt._maybe_raise("delete")
                    yt.videos_db.pop(id, None)
                    return ""
                return _Req(run)
        return V()

    def playlistItems(self):
        yt = self

        class P:
            def list(self, part=None, playlistId=None, maxResults=50, pageToken=None, **kw):
                yt.calls.append(("playlistItems.list", pageToken))
                ids = [i for i, v in yt.videos_db.items() if v["channelId"] == yt.channel_id]
                start = int(pageToken or 0)
                page = ids[start:start + 2]  # tiny pages to exercise pagination
                nxt = str(start + 2) if start + 2 < len(ids) else None
                res = {"items": [{"contentDetails": {"videoId": i}} for i in page]}
                if nxt:
                    res["nextPageToken"] = nxt
                return _Req(lambda: res)
        return P()

    def thumbnails(self):
        yt = self

        class T:
            def set(self, videoId=None, media_body=None, **kw):
                yt.calls.append(("thumbnails.set", videoId))

                def run():
                    yt._maybe_raise("thumbnail")
                    return {}
                return _Req(run)
        return T()

    def commentThreads(self):
        yt = self

        class CT:
            def insert(self, part=None, body=None, **kw):
                yt.calls.append(("commentThreads.insert", body))

                def run():
                    yt._maybe_raise("comment")
                    return {"id": "cmt1"}
                return _Req(run)
        return CT()

    def names(self):
        return [c[0] for c in self.calls]
