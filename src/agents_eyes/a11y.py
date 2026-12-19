"""Accessibility tree reader for agents-eyes — strictly read-only.

Cross-OS driver interface:
  windows : UI Automation (UIA)
  macos   : AXUIElement
  linux   : AT-SPI2

The reader never inspects nodes from excluded apps — the privacy filter
runs before serialization, and live drivers are injectable via
``provider_fn`` so tests never touch a real a11y bus.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass, field

from .config import EyesConfig, load_config
from .privacy import PrivacyMask, WindowInfo

A11Y_DRIVER_METADATA = {
    "win32": "UIA",
    "darwin": "AXUIElement",
    "linux": "AT-SPI2",
}


def a11y_driver() -> str:
    return A11Y_DRIVER_METADATA.get(sys.platform, "AT-SPI2")


@dataclass
class UiNode:
    role: str
    name: str
    bounds: tuple = (0, 0, 0, 0)  # (x, y, width, height)
    children: list = field(default_factory=list)
    focused: bool = False

    def to_dict(self) -> dict:
        out = {
            "role": self.role,
            "name": self.name,
            "bounds": list(self.bounds),
        }
        if self.focused:
            out["focused"] = True
        if self.children:
            out["children"] = [c.to_dict() if isinstance(c, UiNode) else dict(c) for c in self.children]
        return out

    def count_nodes(self) -> int:
        return 1 + sum(c.count_nodes() for c in self.children if isinstance(c, UiNode))


class AccessibilityReader:
    """Privacy-filtered accessibility tree reader.

    ``provider_fn`` (injectable) returns either a UiNode root or a list of
    per-app ``{"app": str, "title": str, "root": UiNode}`` entries. Nodes
    from excluded apps never enter the serialized output.
    """

    def __init__(self, cfg: EyesConfig | None = None, *, provider_fn=None) -> None:
        self.cfg = cfg or load_config()
        self.mask = PrivacyMask(self.cfg.excluded_apps)
        self._provider_fn = provider_fn

    def read_tree(self) -> dict:
        if self._provider_fn is None:
            return {
                "ok": False,
                "driver": a11y_driver(),
                "error": (
                    f"no live {a11y_driver()} provider wired in this build — "
                    "inject provider_fn (tests) or install a platform driver"
                ),
                "nodes": 0,
                "tree": None,
            }
        raw = self._provider_fn()
        entries = raw if isinstance(raw, list) else [{"app": "", "title": "", "root": raw}]
        trees = []
        filtered_out: list = []
        total = 0
        for entry in entries:
            win = WindowInfo(
                title=str(entry.get("title", "")),
                app_name=str(entry.get("app", "")),
                bounds=tuple(entry.get("bounds", (0, 0, 0, 0))),
            )
            if self.mask.is_excluded(win):
                filtered_out.append(win.app_name or win.title)
                continue
            root = entry.get("root")
            if root is None:
                continue
            tree = root.to_dict() if isinstance(root, UiNode) else dict(root)
            trees.append({"app": win.app_name, "title": win.title, "tree": tree})
            if isinstance(root, UiNode):
                total += root.count_nodes()
        return {
            "ok": True,
            "driver": a11y_driver(),
            "nodes": total,
            "trees": trees,
            "filtered_apps": filtered_out,
        }
