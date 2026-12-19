"""MCP tool tests — read-only tool surface."""
from __future__ import annotations

import json

from agents_eyes.mcp_server import (
    eyes_a11y_tree,
    eyes_capture,
    eyes_ocr,
    eyes_privacy_check,
    eyes_status,
)


def test_status_tool_reports_read_only():
    payload = json.loads(eyes_status())
    assert payload["ok"] is True
    assert payload["side_effects"] == "read-only"
    assert payload["consent_granted"] is False
    assert payload["driver"]["capture"]
    assert payload["a11y_driver"]


def test_capture_tool_fails_closed_without_consent():
    payload = json.loads(eyes_capture())
    assert payload["ok"] is False
    assert "consent" in payload["error"]


def test_a11y_tool_returns_structured_result():
    payload = json.loads(eyes_a11y_tree())
    assert "ok" in payload
    assert "driver" in payload


def test_ocr_tool_reports_missing_engine_as_data(tmp_path):
    payload = json.loads(eyes_ocr(str(tmp_path / "x.png")))
    assert payload["ok"] is False
    assert "agents-eyes[ocr]" in payload["error"] or "error" in payload


def test_privacy_check_tool():
    excluded = json.loads(eyes_privacy_check(title="1Password — Vault", app="1password"))
    assert excluded["excluded"] is True
    clean = json.loads(eyes_privacy_check(title="main.py", app="code"))
    assert clean["excluded"] is False


def test_tool_surface_is_strictly_read_only():
    """The MCP server exposes exactly the five read-only tools — nothing else."""
    import agents_eyes.mcp_server as srv

    tools = {name for name in dir(srv) if name.startswith("eyes_")}
    assert tools == {"eyes_status", "eyes_capture", "eyes_a11y_tree", "eyes_ocr", "eyes_privacy_check"}
