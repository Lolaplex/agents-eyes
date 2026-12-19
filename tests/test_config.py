"""Config and privacy unit tests."""
from __future__ import annotations

import json

from agents_eyes.config import (
    DEFAULT_EXCLUDED_APPS,
    EyesConfig,
    config_file,
    load_config,
    save_config,
    update_config,
)
from agents_eyes.privacy import PrivacyMask, WindowInfo


def test_defaults_match_spec():
    cfg = EyesConfig()
    assert cfg.consent_granted is False
    assert cfg.consent_scope == ""
    assert cfg.max_width == 1280
    assert cfg.artifact_ttl_s == 300
    assert cfg.change_threshold == 0.0
    for mandatory in ("1password", "bitwarden", "keepass", "sparkasse", "signal", "incognito"):
        assert mandatory in cfg.excluded_apps


def test_default_exclusion_list_complete():
    expected = {
        "1password", "bitwarden", "keepass", "keepassxc", "lastpass", "dashlane",
        "protonpass", "bank", "sparkasse", "ing", "dkb", "signal", "whatsapp",
        "telegram", "incognito", "inprivate",
    }
    assert expected.issubset(set(DEFAULT_EXCLUDED_APPS))


def test_roundtrip_persistence(tmp_path):
    path = tmp_path / "eyes.json"
    cfg = EyesConfig(consent_granted=True, consent_scope="host", max_width=800)
    save_config(cfg, path)
    loaded = load_config(path)
    assert loaded.consent_granted is True
    assert loaded.consent_scope == "host"
    assert loaded.max_width == 800
    assert loaded.excluded_apps == cfg.excluded_apps


def test_missing_and_corrupt_file_returns_defaults(tmp_path):
    assert load_config(tmp_path / "nope.json").consent_granted is False
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    assert load_config(bad).max_width == 1280


def test_unknown_keys_ignored_and_exclusions_normalized(tmp_path):
    path = tmp_path / "eyes.json"
    path.write_text(json.dumps({
        "consent_granted": True,
        "unknown_future_key": 1,
        "excluded_apps": ["  Signal ", "", "KEEPASS"],
    }), encoding="utf-8")
    cfg = load_config(path)
    assert cfg.consent_granted is True
    assert cfg.excluded_apps == ["signal", "keepass"]


def test_update_config_rejects_unknown_keys(tmp_path):
    import pytest
    with pytest.raises(KeyError):
        update_config(tmp_path / "eyes.json", no_such_key=1)


def test_config_file_override(tmp_path, monkeypatch):
    target = tmp_path / "custom.json"
    monkeypatch.setenv("AGENTS_EYES_CONFIG", str(target))
    assert config_file() == target


def test_privacy_mask_empty_config_excludes_nothing():
    mask = PrivacyMask([])
    assert not mask.is_excluded(WindowInfo(title="1Password", app_name="1password"))


def test_window_info_to_dict():
    win = WindowInfo(title="t", app_name="a", bounds=(1, 2, 3, 4))
    assert win.to_dict() == {"title": "t", "app_name": "a", "bounds": [1, 2, 3, 4]}
