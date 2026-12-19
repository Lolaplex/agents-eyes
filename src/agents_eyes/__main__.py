"""CLI entry point for agents-eyes — every verb strictly read-only."""
from __future__ import annotations

import argparse
import json
import sys

from . import __version__
from .a11y import AccessibilityReader, a11y_driver
from .capture import (
    ChangeGatedCapture,
    capture_backend,
    driver_info,
    prune_expired_artifacts,
    write_artifact,
)
from .config import artifacts_dir, config_file, load_config, save_config
from .ocr import VisionOcrBridge
from .privacy import ConsentRequiredError, PrivacyMask, WindowInfo

READ_ONLY = "read-only"

_CONTRACT_NOTE = {
    "field": "side_effects",
    "rule": (
        "Read commands[name].side_effects. "
        "Missing side_effects metadata means mutating. "
        "agents-eyes is a strictly read-only perception plane: every verb "
        "reports read-only and no mouse/keyboard mutation API exists."
    ),
}


def _cmd(summary: str, *, side_effects: str, args: list | None = None) -> dict:
    assert side_effects == READ_ONLY, "agents-eyes verbs are read-only by design"
    return {
        "summary": summary,
        "side_effects": side_effects,
        "args": args or [],
    }


def help_json() -> dict:
    return {
        "name": "agents-eyes",
        "version": __version__,
        "description": "Strictly read-only visual perception feeler for AI coding agents.",
        "contract": _CONTRACT_NOTE,
        "commands": {
            "status": _cmd("readiness probe: drivers, consent, privacy config", side_effects=READ_ONLY),
            "capture": _cmd("one change-gated, privacy-masked screen frame", side_effects=READ_ONLY,
                            args=[{"name": "--include-data", "help": "embed raw bytes as hex in the JSON output"}]),
            "a11y": _cmd("privacy-filtered accessibility tree of visible windows", side_effects=READ_ONLY),
            "ocr": _cmd("OCR one image into structured text boxes", side_effects=READ_ONLY,
                        args=[{"name": "image", "help": "path to the image file"}]),
            "privacy": _cmd("check a window title/app against the exclusion list", side_effects=READ_ONLY,
                            args=[{"name": "--title", "help": "window title"}, {"name": "--app", "help": "application name"}]),
            "consent": _cmd("inspect, grant, or revoke the capture consent gate", side_effects=READ_ONLY,
                            args=[{"name": "--grant", "help": "grant consent (writes eyes.json consent flag)"},
                                  {"name": "--revoke", "help": "revoke consent"},
                                  {"name": "--scope", "help": "consent scope label, e.g. host"}]),
            "serve": _cmd("run the FastMCP server (read-only tools only)", side_effects=READ_ONLY),
        },
        "flags": ["--help-json"],
    }


def _print_json(payload) -> None:
    print(json.dumps(payload, indent=2, sort_keys=True))


def _cmd_status(_args) -> int:
    cfg = load_config()
    _print_json({
        "ok": True,
        "version": __version__,
        "config": str(config_file()),
        "capture_backend": capture_backend(),
        "driver": driver_info(),
        "a11y_driver": a11y_driver(),
        "consent_granted": cfg.consent_granted,
        "consent_scope": cfg.consent_scope,
        "excluded_apps": cfg.excluded_apps,
        "max_width": cfg.max_width,
        "artifact_ttl_s": cfg.artifact_ttl_s,
        "side_effects": READ_ONLY,
    })
    return 0


def _cmd_capture(args) -> int:
    cfg = load_config()
    try:
        capture = ChangeGatedCapture(cfg)
        frame = capture.capture() if args.all else capture.capture_delta()
    except ConsentRequiredError as exc:
        _print_json({"ok": False, "error": str(exc), "consent_required": True})
        return 1
    except Exception as exc:  # noqa: BLE001 - CLI reports loud errors as data
        _print_json({"ok": False, "error": str(exc)})
        return 1
    if frame is None:
        _print_json({"ok": True, "changed": False, "frame": None})
        return 0
    artifact = write_artifact(frame)
    prune_expired_artifacts(artifacts_dir(), cfg.artifact_ttl_s)
    _print_json({
        "ok": True,
        "changed": True,
        "frame": frame.to_dict(include_data=bool(args.include_data)),
        "artifact": str(artifact) if artifact else None,
    })
    return 0


def _cmd_a11y(_args) -> int:
    reader = AccessibilityReader(load_config())
    _print_json(reader.read_tree())
    return 0


def _cmd_ocr(args) -> int:
    try:
        result = VisionOcrBridge().run(args.image)
    except Exception as exc:  # noqa: BLE001
        _print_json({"ok": False, "error": str(exc)})
        return 1
    _print_json({"ok": True, **result.to_dict()})
    return 0


def _cmd_privacy(args) -> int:
    cfg = load_config()
    mask = PrivacyMask(cfg.excluded_apps)
    window = WindowInfo(title=args.title or "", app_name=args.app or "")
    _print_json({
        "ok": True,
        "title": args.title or "",
        "app": args.app or "",
        "excluded": mask.is_excluded(window),
        "excluded_apps": cfg.excluded_apps,
    })
    return 0 if not mask.is_excluded(window) else 0


def _cmd_consent(args) -> int:
    cfg = load_config()
    if args.grant:
        cfg.consent_granted = True
        cfg.consent_scope = (args.scope or "").strip() or "host"
        save_config(cfg)
        _print_json({"ok": True, "consent_granted": True, "consent_scope": cfg.consent_scope})
        return 0
    if args.revoke:
        cfg.consent_granted = False
        cfg.consent_scope = ""
        save_config(cfg)
        _print_json({"ok": True, "consent_granted": False})
        return 0
    _print_json({
        "ok": True,
        "consent_granted": cfg.consent_granted,
        "consent_scope": cfg.consent_scope,
        "hint": "agents-eyes consent --grant --scope host",
    })
    return 0


def _cmd_serve(_args) -> int:
    from .mcp_server import serve

    return int(serve() or 0)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="agents-eyes",
        description="Strictly read-only visual perception for AI coding agents.",
    )
    parser.add_argument("--help-json", action="store_true",
                        help="Emit the machine-readable CLI contract as JSON.")
    parser.add_argument("--version", action="version", version=f"agents-eyes {__version__}")
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("status", help="readiness probe")

    cap = sub.add_parser("capture", help="capture one change-gated frame")
    cap.add_argument("--include-data", action="store_true", help="embed raw frame bytes as hex")
    cap.add_argument("--all", action="store_true", help="bypass the change gate for this capture")

    sub.add_parser("a11y", help="privacy-filtered accessibility tree")

    oc = sub.add_parser("ocr", help="OCR one image")
    oc.add_argument("image")

    pv = sub.add_parser("privacy", help="check the exclusion list")
    pv.add_argument("--title", default="")
    pv.add_argument("--app", default="")

    co = sub.add_parser("consent", help="inspect/grant/revoke the consent gate")
    co.add_argument("--grant", action="store_true")
    co.add_argument("--revoke", action="store_true")
    co.add_argument("--scope", default="")

    sub.add_parser("serve", help="run the FastMCP server")
    return parser


_COMMANDS = {
    "status": _cmd_status,
    "capture": _cmd_capture,
    "a11y": _cmd_a11y,
    "ocr": _cmd_ocr,
    "privacy": _cmd_privacy,
    "consent": _cmd_consent,
    "serve": _cmd_serve,
}


def main(argv: list | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if getattr(args, "help_json", False):
        _print_json(help_json())
        return 0
    handler = _COMMANDS.get(args.command or "")
    if handler is None:
        parser.print_help()
        return 2
    return int(handler(args) or 0)


if __name__ == "__main__":
    raise SystemExit(main())
