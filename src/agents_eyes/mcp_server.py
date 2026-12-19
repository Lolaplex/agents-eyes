"""FastMCP server for agents-eyes — strictly read-only perception tools.

Exposes status, change-gated capture, the privacy-filtered accessibility
tree, OCR, and the privacy exclusion check over the zero-dependency
``agents_workspace.mcpserve`` shim (FastMCP fallback). No mutation verbs
exist here by design.
"""
from __future__ import annotations

import json
import sys

try:
    from agents_workspace.mcpserve import MCPServer as FastMCP
except ImportError:  # pragma: no cover - legacy fallback
    from mcp.server.fastmcp import FastMCP

from . import __version__
from .a11y import AccessibilityReader, a11y_driver
from .capture import (
    ChangeGatedCapture,
    capture_backend,
    driver_info,
    prune_expired_artifacts,
    write_artifact,
)
from .config import artifacts_dir, load_config
from .ocr import VisionOcrBridge
from .privacy import ConsentRequiredError, PrivacyMask, WindowInfo

mcp = FastMCP("agents-eyes")


def _error(exc: Exception) -> str:
    return json.dumps({"ok": False, "error": str(exc)})


@mcp.tool()
def eyes_status() -> str:
    """Report agents-eyes readiness: version, drivers, consent, privacy list."""
    cfg = load_config()
    return json.dumps({
        "ok": True,
        "version": __version__,
        "platform": sys.platform,
        "capture_backend": capture_backend(),
        "driver": driver_info(),
        "a11y_driver": a11y_driver(),
        "consent_granted": cfg.consent_granted,
        "consent_scope": cfg.consent_scope,
        "excluded_apps": cfg.excluded_apps,
        "max_width": cfg.max_width,
        "artifact_ttl_s": cfg.artifact_ttl_s,
        "side_effects": "read-only",
    }, sort_keys=True)


@mcp.tool()
def eyes_capture() -> str:
    """Capture one change-gated screen frame (read-only). Fails closed
    without consent; omitted when the active window is privacy-excluded."""
    cfg = load_config()
    try:
        capture = ChangeGatedCapture(cfg)
        frame = capture.capture_delta()
        if frame is None:
            return json.dumps({"ok": True, "changed": False, "frame": None})
        artifact = write_artifact(frame)
        prune_expired_artifacts(artifacts_dir(), cfg.artifact_ttl_s)
        return json.dumps({
            "ok": True,
            "changed": True,
            "frame": frame.to_dict(),
            "artifact": str(artifact) if artifact else None,
        })
    except ConsentRequiredError as exc:
        return _error(exc)
    except Exception as exc:  # noqa: BLE001 - tools report errors as data
        return _error(exc)


@mcp.tool()
def eyes_a11y_tree() -> str:
    """Serialize the privacy-filtered accessibility tree (read-only)."""
    cfg = load_config()
    reader = AccessibilityReader(cfg)
    return json.dumps(reader.read_tree())


@mcp.tool()
def eyes_ocr(image: str) -> str:
    """OCR one image into structured text boxes (read-only)."""
    try:
        result = VisionOcrBridge().run(image)
        return json.dumps({"ok": True, **result.to_dict()})
    except Exception as exc:  # noqa: BLE001
        return _error(exc)


@mcp.tool()
def eyes_privacy_check(title: str = "", app: str = "") -> str:
    """Check whether a window title/app hits the privacy exclusion list."""
    cfg = load_config()
    mask = PrivacyMask(cfg.excluded_apps)
    window = WindowInfo(title=title, app_name=app)
    return json.dumps({
        "ok": True,
        "title": title,
        "app": app,
        "excluded": mask.is_excluded(window),
        "excluded_apps": cfg.excluded_apps,
    })


def serve() -> int:
    mcp.run()
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(serve())
