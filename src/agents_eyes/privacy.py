"""Privacy gate for agents-eyes.

The mask runs BEFORE any frame enters RAM/IPC/storage: excluded windows
never contribute pixels to the perception plane. The consent gate fails
closed — no consent, no capture, no exceptions.
"""
from __future__ import annotations

from dataclasses import dataclass

from .config import EyesConfig


class ConsentRequiredError(RuntimeError):
    """Raised when a capture path runs before explicit consent."""

    def __init__(self) -> None:
        super().__init__(
            "agents-eyes capture requires explicit consent — "
            "run `agents-eyes consent --grant --scope host` first"
        )


def require_consent(cfg: EyesConfig) -> None:
    """Fail closed unless consent was explicitly granted."""
    if not getattr(cfg, "consent_granted", False):
        raise ConsentRequiredError()


@dataclass
class WindowInfo:
    title: str
    app_name: str
    bounds: tuple = (0, 0, 0, 0)  # (x, y, width, height)

    def to_dict(self) -> dict:
        return {
            "title": self.title,
            "app_name": self.app_name,
            "bounds": list(self.bounds),
        }


class PrivacyMask:
    """Case-insensitive substring exclusion over window titles/app names."""

    def __init__(self, excluded_apps: list | None = None) -> None:
        self.excluded_apps = [str(a).strip().lower() for a in (excluded_apps or []) if str(a).strip()]

    def is_excluded(self, window: WindowInfo) -> bool:
        haystacks = ((window.title or "").lower(), (window.app_name or "").lower())
        for needle in self.excluded_apps:
            for hay in haystacks:
                if needle in hay and hay:
                    return True
        return False

    def filter_windows(self, windows: list) -> tuple:
        """Split into (allowed, excluded) preserving order in both lists."""
        allowed, excluded = [], []
        for win in windows:
            (excluded if self.is_excluded(win) else allowed).append(win)
        return allowed, excluded

    def mask_regions(self, frame_bytes: bytes, width: int, height: int,
                     excluded_bounds: list, *, channels: int = 4) -> bytes:
        """Black out excluded rectangles in a raw RGB/RGBA buffer.

        Pure stdlib byte surgery — the mask must be able to run before any
        optional imaging dependency is even importable.
        """
        if not excluded_bounds or not frame_bytes or width <= 0 or height <= 0:
            return frame_bytes
        buf = bytearray(frame_bytes)
        stride = width * channels
        for bounds in excluded_bounds:
            try:
                x, y, w, h = (int(v) for v in bounds[:4])
            except (TypeError, ValueError):
                continue
            x0 = max(0, min(x, width))
            y0 = max(0, min(y, height))
            x1 = max(0, min(x + w, width))
            y1 = max(0, min(y + h, height))
            for row in range(y0, y1):
                start = row * stride + x0 * channels
                end = row * stride + x1 * channels
                # Solid black; keep alpha opaque where the buffer carries it.
                for i in range(start, end, channels):
                    buf[i] = 0
                    buf[i + 1] = 0
                    buf[i + 2] = 0
                    if channels == 4:
                        buf[i + 3] = 255
        return bytes(buf)
