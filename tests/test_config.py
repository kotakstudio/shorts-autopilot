import os
import pytest
from shorts_autopilot.config import load_config, ConfigError

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXAMPLE = os.path.join(ROOT, "examples", "config.example.yaml")


def write(tmp_path, text):
    p = tmp_path / "config.yaml"
    p.write_text(text, encoding="utf-8")
    return str(p)


def test_loads_example():
    cfg = load_config(EXAMPLE)
    assert list(cfg.accounts) == ["main"]
    assert cfg.timezone == "UTC"
    assert cfg.default_publish_time == "19:00"
    assert cfg.queue_resume_time == "12:00"
    acc = cfg.accounts["main"]
    assert (acc.language, acc.category_id, acc.made_for_kids, acc.default_privacy) == ("en", "1", False, "private")


def test_unknown_privacy_rejected(tmp_path):
    p = write(tmp_path, "timezone: UTC\naccounts:\n  a:\n    default_privacy: secret\n")
    with pytest.raises(ConfigError, match="default_privacy"):
        load_config(p)


def test_bad_timezone_rejected(tmp_path):
    p = write(tmp_path, "timezone: Mars/Base\naccounts:\n  a: {}\n")
    with pytest.raises(ConfigError, match="timezone"):
        load_config(p)


def test_secrets_dir_expands_tilde(tmp_path):
    p = write(tmp_path, "secrets_dir: ~/x-secrets\ntimezone: UTC\naccounts:\n  a: {}\n")
    assert load_config(p).secrets_dir == os.path.join(os.path.expanduser("~"), "x-secrets")


def test_no_accounts_rejected(tmp_path):
    p = write(tmp_path, "timezone: UTC\naccounts: {}\n")
    with pytest.raises(ConfigError, match="accounts"):
        load_config(p)
