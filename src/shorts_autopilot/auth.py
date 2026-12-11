"""OAuth login and token handling. Secrets never live in the project folder."""
from __future__ import annotations

import json
import os
import re
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials

from .config import Config

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.force-ssl",  # thumbnails, delete, comments
]


class AuthError(Exception):
    """Login is missing, expired or impossible; the message says what to do."""


def token_path(cfg: Config, account: str, suffix: str = "") -> str:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", account):
        raise AuthError(f"account name '{account}' may only use letters, digits, - and _")
    return os.path.join(cfg.secrets_dir, f"token-{account}{suffix}.json")


def client_secret_path(cfg: Config) -> str:
    return os.path.join(cfg.secrets_dir, "client_secret.json")


def _browser_login(flow, timeout: int = 600):
    """Local redirect server that keeps serving until the code arrives.

    The stock run_local_server() serves a single request; Chrome's speculative pre-connections can
    consume it and leave the login hanging. The server starts BEFORE the browser opens, because on
    Windows webbrowser.open() may block until a freshly started browser exits.
    """
    result, done = {}, threading.Event()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            q = parse_qs(urlparse(self.path).query)
            if "code" in q or "error" in q:
                result.update({k: v[0] for k, v in q.items()})
                msg = "Login complete. You can close this window." if "code" in q else "Login refused: " + q["error"][0]
                done.set()
            else:
                msg = "Waiting for login..."
            body = msg.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer(("localhost", 0), Handler)
    srv.daemon_threads = True
    flow.redirect_uri = f"http://localhost:{srv.server_address[1]}/"
    url, state = flow.authorization_url(prompt="consent", access_type="offline")
    threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.5}, daemon=True).start()
    print("If your browser does not open, visit:\n" + url, flush=True)
    threading.Thread(target=webbrowser.open, args=(url,), kwargs={"new": 1}, daemon=True).start()
    ok = done.wait(timeout=timeout)
    threading.Thread(target=srv.shutdown, daemon=True).start()
    if not ok:
        raise AuthError(f"login not completed within {timeout // 60} minutes")
    if "error" in result:
        raise AuthError("login refused: " + result["error"])
    if result.get("state") != state:
        raise AuthError("login state mismatch; please try again")
    flow.fetch_token(code=result["code"], timeout=60)
    return flow.credentials


def get_credentials(cfg: Config, account: str, scopes=SCOPES, suffix: str = "", interactive: bool = False):
    path = token_path(cfg, account, suffix)
    cred = None
    if os.path.exists(path):
        granted = set(json.load(open(path, encoding="utf-8")).get("scopes") or [])
        if set(scopes) <= granted:
            cred = Credentials.from_authorized_user_file(path, scopes)
    if cred and cred.valid:
        return cred
    if cred and cred.expired and cred.refresh_token:
        try:
            cred.refresh(Request())
        except RefreshError:
            cred = None
            if not interactive:
                raise AuthError(f"the saved login for '{account}' was revoked or expired. "
                                f"Run: autopilot login --account {account}")
        if cred:
            _save(path, cred)
            return cred
    if not interactive:
        raise AuthError(f"no saved login for '{account}'. Run: autopilot login --account {account}")
    cred = _fresh_login(cfg, scopes)
    _save(path, cred)
    return cred


def _fresh_login(cfg: Config, scopes):
    secret = client_secret_path(cfg)
    if not os.path.exists(secret):
        raise AuthError(f"missing {secret}. Create a Google OAuth client and download client_secret.json "
                        "as described in docs/OAUTH-SETUP.md")
    from google_auth_oauthlib.flow import InstalledAppFlow
    return _browser_login(InstalledAppFlow.from_client_secrets_file(secret, scopes))


def _save(path: str, cred) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(cred.to_json())


def get_youtube(cfg: Config, account: str, interactive: bool = False):
    from googleapiclient.discovery import build
    return build("youtube", "v3", credentials=get_credentials(cfg, account, interactive=interactive),
                 cache_discovery=False)


def login(cfg: Config, account: str) -> str:
    """Force a fresh browser login and return the channel title it is connected to."""
    from googleapiclient.discovery import build
    cred = _fresh_login(cfg, SCOPES)          # old token is kept until the new login succeeds
    _save(token_path(cfg, account), cred)
    yt = build("youtube", "v3", credentials=cred, cache_discovery=False)
    items = yt.channels().list(part="snippet", mine=True).execute().get("items", [])
    if not items:
        raise AuthError("this Google account has no YouTube channel; pick the right account/brand channel when logging in")
    return items[0]["snippet"]["title"]
