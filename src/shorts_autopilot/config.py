"""Load and validate config.yaml."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import yaml

PRIVACY = ("private", "unlisted", "public")


class ConfigError(Exception):
    """config.yaml is missing, unreadable or invalid."""


@dataclass
class AccountCfg:
    language: str = "en"
    category_id: str = "1"
    made_for_kids: bool = False
    default_privacy: str = "private"


@dataclass
class Config:
    accounts: dict = field(default_factory=dict)
    secrets_dir: str = os.path.join(os.path.expanduser("~"), ".shorts-autopilot")
    timezone: str = "UTC"
    default_publish_time: str = "19:00"
    queue_resume_time: str = "12:00"

    def account(self, name: str) -> AccountCfg:
        if name not in self.accounts:
            raise ConfigError(f"account '{name}' is not in config.yaml (known: {', '.join(self.accounts)})")
        return self.accounts[name]


def _hhmm(value, key: str) -> str:
    value = str(value)
    if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", value):
        raise ConfigError(f"{key} must be HH:MM (24h), got '{value}'")
    return value


def load_config(path: str) -> Config:
    try:
        with open(path, encoding="utf-8") as f:
            raw = yaml.safe_load(f) or {}
    except FileNotFoundError:
        raise ConfigError(f"config file not found: {path} (copy examples/config.example.yaml to config.yaml)")
    except yaml.YAMLError as e:
        raise ConfigError(f"config file is not valid YAML: {e}")

    tz = str(raw.get("timezone", "UTC"))
    try:
        ZoneInfo(tz)
    except (ZoneInfoNotFoundError, ValueError):
        raise ConfigError(f"timezone '{tz}' is not a valid IANA timezone (e.g. UTC, America/New_York)")

    cfg = Config(timezone=tz)
    if raw.get("secrets_dir"):
        cfg.secrets_dir = os.path.normpath(os.path.expanduser(str(raw["secrets_dir"])))
    cfg.default_publish_time = _hhmm(raw.get("default_publish_time", "19:00"), "default_publish_time")
    cfg.queue_resume_time = _hhmm((raw.get("queue") or {}).get("resume_time", "12:00"), "queue.resume_time")

    accounts = raw.get("accounts") or {}
    if not accounts:
        raise ConfigError("config.yaml needs at least one entry under accounts:")
    for name, a in accounts.items():
        a = a or {}
        privacy = str(a.get("default_privacy", "private"))
        if privacy not in PRIVACY:
            raise ConfigError(f"accounts.{name}.default_privacy must be one of {PRIVACY}, got '{privacy}'")
        cfg.accounts[str(name)] = AccountCfg(
            language=str(a.get("language", "en")),
            category_id=str(a.get("category_id", "1")),
            made_for_kids=bool(a.get("made_for_kids", False)),
            default_privacy=privacy,
        )
    return cfg
