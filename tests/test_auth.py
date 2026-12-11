import json
import os
import pytest
from google.auth.exceptions import RefreshError
from shorts_autopilot import auth
from shorts_autopilot.auth import AuthError, token_path, get_youtube
from shorts_autopilot.config import Config, AccountCfg


def cfg(tmp_path):
    return Config(accounts={"main": AccountCfg()}, secrets_dir=str(tmp_path))


def test_token_path_per_account(tmp_path):
    c = cfg(tmp_path)
    assert token_path(c, "main") == os.path.join(str(tmp_path), "token-main.json")


def test_bad_account_name_rejected(tmp_path):
    with pytest.raises(AuthError):
        token_path(cfg(tmp_path), "../evil")


def test_missing_client_secret_hint(tmp_path):
    with pytest.raises(AuthError) as e:
        get_youtube(cfg(tmp_path), "main", interactive=True)
    assert "client_secret.json" in str(e.value) and "OAUTH-SETUP.md" in str(e.value)


def test_no_token_non_interactive_says_login(tmp_path):
    with pytest.raises(AuthError, match="autopilot login --account main"):
        get_youtube(cfg(tmp_path), "main")


def test_revoked_token_gives_login_hint(tmp_path, monkeypatch):
    c = cfg(tmp_path)
    open(token_path(c, "main"), "w").write(json.dumps({"scopes": auth.SCOPES}))

    class Cred:
        valid, expired, refresh_token = False, True, "r"

        def refresh(self, req):
            raise RefreshError("invalid_grant: Token has been expired or revoked.")

    monkeypatch.setattr(auth.Credentials, "from_authorized_user_file", staticmethod(lambda p, s: Cred()))
    with pytest.raises(AuthError, match="autopilot login --account main"):
        get_youtube(c, "main")
