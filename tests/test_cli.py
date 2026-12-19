"""CLI contract tests — every verb strictly read-only."""
from __future__ import annotations

import json
import subprocess
import sys


def run_cli(*argv) -> tuple:
    proc = subprocess.run(
        [sys.executable, "-m", "agents_eyes", *argv],
        capture_output=True, text=True, timeout=60,
    )
    return proc.returncode, proc.stdout, proc.stderr


def test_help_json_reports_read_only_on_every_verb():
    rc, out, err = run_cli("--help-json")
    assert rc == 0, err
    spec = json.loads(out)
    assert spec["name"] == "agents-eyes"
    commands = spec["commands"]
    assert len(commands) >= 7, f"expected all verbs, got {sorted(commands)}"
    for name in ("status", "capture", "a11y", "ocr", "privacy", "consent", "serve"):
        assert name in commands, f"verb {name} missing from the contract"
    for name, meta in commands.items():
        assert meta.get("side_effects") == "read-only", (
            f"verb {name} does not report side_effects read-only"
        )


def test_help_json_shape_documents_the_contract_rule():
    rc, out, _err = run_cli("--help-json")
    assert rc == 0
    spec = json.loads(out)
    assert spec["contract"]["field"] == "side_effects"
    assert "read-only" in spec["contract"]["rule"]


def test_package_has_zero_mutation_apis():
    """Hard invariant: no mouse/keyboard mutation surface anywhere."""
    import agents_eyes.capture as capture
    import agents_eyes.a11y as a11y
    import agents_eyes.privacy as privacy
    import agents_eyes.mcp_server as mcp_server
    import agents_eyes.config as config

    banned_fragments = (
        "set_cursor", "move_mouse", "click", "type_text", "key_press",
        "press_key", "send_keys", "inject_input", "set_focus",
        "mouse_event", "keybd_event", "SendInput",
    )
    for module in (capture, a11y, privacy, mcp_server, config):
        path = module.__file__
        with open(path, encoding="utf-8") as fh:
            src = fh.read().lower()
        for fragment in banned_fragments:
            assert fragment.lower() not in src, (
                f"mutation API fragment {fragment!r} found in {path}"
            )


def test_status_verb_runs():
    rc, out, err = run_cli("status")
    assert rc == 0, err
    payload = json.loads(out)
    assert payload["ok"] is True
    assert payload["side_effects"] == "read-only"
    assert payload["consent_granted"] is False


def test_consent_grant_revoke_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENTS_EYES_CONFIG", str(tmp_path / "eyes.json"))
    rc, out, _ = run_cli("consent")
    assert rc == 0
    assert json.loads(out)["consent_granted"] is False

    rc, out, err = run_cli("consent", "--grant", "--scope", "host")
    assert rc == 0, err
    assert json.loads(out)["consent_granted"] is True

    rc, out, _ = run_cli("consent")
    assert json.loads(out)["consent_granted"] is True

    rc, out, _ = run_cli("consent", "--revoke")
    assert rc == 0
    rc, out, _ = run_cli("consent")
    assert json.loads(out)["consent_granted"] is False
