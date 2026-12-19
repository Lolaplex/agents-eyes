"""Configuration management for agents-eyes.

``eyes.json`` lives on the host root next to ``ears.json``/``voice.json`` —
consent state, privacy exclusions and capture settings are host infra, not
workspace data. ``AGENTS_EYES_CONFIG`` overrides for tests and standalone
use.
"""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

try:
    from agents_workspace import Host
except ImportError:  # pragma: no cover - agents-workspace is a hard dep
    Host = None  # type: ignore[assignment]

#: Mandatory default privacy exclusion list. Password managers, banking,
#: messengers and private-browsing markers — matched case-insensitively as
#: substrings against window titles and app names. Users may extend this
#: list; the defaults ship in every fresh config.
DEFAULT_EXCLUDED_APPS: list[str] = [
    "1password",
    "bitwarden",
    "keepass",
    "keepassxc",
    "lastpass",
    "dashlane",
    "protonpass",
    "bank",
    "sparkasse",
    "ing",
    "dkb",
    "signal",
    "whatsapp",
    "telegram",
    "incognito",
    "inprivate",
]


def _fallback_host_dir() -> Path:
    raw = os.environ.get("AGENTS_HOST_DIR", "").strip()
    return Path(raw).expanduser() if raw else Path.home() / ".agents"


def host_dir() -> Path:
    if Host is not None:
        return Path(Host.from_env().dir)
    return _fallback_host_dir()


def config_file() -> Path:
    override = os.environ.get("AGENTS_EYES_CONFIG")
    if override:
        return Path(override)
    return host_dir() / "eyes.json"


def artifacts_dir() -> Path:
    override = os.environ.get("AGENTS_EYES_ARTIFACTS")
    if override:
        return Path(override)
    return host_dir() / "eyes_frames"


@dataclass
class EyesConfig:
    consent_granted: bool = False
    consent_scope: str = ""
    excluded_apps: list = field(default_factory=lambda: list(DEFAULT_EXCLUDED_APPS))
    max_width: int = 1280
    artifact_ttl_s: int = 300
    change_threshold: float = 0.0

    @classmethod
    def from_dict(cls, data: dict) -> "EyesConfig":
        if not isinstance(data, dict):
            return cls()
        known = {f for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        kwargs = {}
        for key, value in data.items():
            if key in known:
                kwargs[key] = value
        cfg = cls(**kwargs)
        cfg.excluded_apps = [str(k).strip().lower() for k in (cfg.excluded_apps or []) if str(k).strip()]
        cfg.consent_scope = str(cfg.consent_scope or "")
        return cfg

    def to_dict(self) -> dict:
        return asdict(self)


def load_config(path: Path | None = None) -> EyesConfig:
    target = path or config_file()
    try:
        raw = target.read_text(encoding="utf-8")
    except (OSError, ValueError):
        return EyesConfig()
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return EyesConfig()
    return EyesConfig.from_dict(data)


def save_config(cfg: EyesConfig, path: Path | None = None) -> Path:
    target = path or config_file()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(cfg.to_dict(), indent=2, sort_keys=True) + "\n",
                      encoding="utf-8")
    return target


def update_config(path: Path | None = None, **fields) -> EyesConfig:
    cfg = load_config(path)
    data = cfg.to_dict()
    for key, value in fields.items():
        if key not in data:
            raise KeyError(f"unknown eyes config key: {key}")
        data[key] = value
    cfg = EyesConfig.from_dict(data)
    save_config(cfg, path)
    return cfg
