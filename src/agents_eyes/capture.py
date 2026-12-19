"""Screen capture for agents-eyes — strictly read-only, consent-gated,
privacy-masked, change-gated, ephemeral.

Cross-OS driver metadata:
  windows : DXGI / Windows.Graphics.Capture (WGC)
  macos   : ScreenCaptureKit
  linux   : xdg-desktop-portal / XShm

Runtime capture uses ``mss`` when the ``capture`` extra is installed; every
touchpoint is injectable (``grab_fn``, ``windows_fn``) so tests never touch
a real display server.
"""
from __future__ import annotations

import hashlib
import os
import sys
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from .config import EyesConfig, artifacts_dir, load_config
from .privacy import PrivacyMask, WindowInfo, require_consent

DRIVER_METADATA = {
    "win32": {"capture": "DXGI/WGC", "runtime": "mss"},
    "darwin": {"capture": "ScreenCaptureKit", "runtime": "mss"},
    "linux": {"capture": "xdg-desktop-portal/XShm", "runtime": "mss"},
}


def driver_info() -> dict:
    key = sys.platform if sys.platform in DRIVER_METADATA else "linux"
    return {"platform": sys.platform, **DRIVER_METADATA[key]}


def capture_backend() -> str:
    try:
        import mss  # noqa: F401
        return "mss"
    except ImportError:
        return "unavailable"


@dataclass
class ScreenFrame:
    frame_id: str
    ts: float
    width: int
    height: int
    sha256: str
    bytes_len: int
    display_id: int = 0
    scale_factor: float = 1.0
    active_window: dict | None = None
    masked_windows: list = field(default_factory=list)
    data: bytes | None = None

    def to_dict(self, *, include_data: bool = False) -> dict:
        out = {
            "frame_id": self.frame_id,
            "ts": self.ts,
            "width": self.width,
            "height": self.height,
            "sha256": self.sha256,
            "bytes_len": self.bytes_len,
            "display_id": self.display_id,
            "scale_factor": self.scale_factor,
            "active_window": self.active_window,
            "masked_windows": list(self.masked_windows),
            "omitted": self.data is None,
        }
        if include_data and self.data is not None:
            out["data_hex"] = self.data.hex()
        return out


def _grab_mss(max_width: int) -> tuple:
    """Live capture through mss — returns (width, height, rgba_bytes)."""
    try:
        import mss
    except ImportError as exc:
        raise RuntimeError(
            "live capture requires the capture extra — pip install agents-eyes[capture]"
        ) from exc
    with mss.mss() as sct:
        monitor = sct.monitors[1] if len(sct.monitors) > 1 else sct.monitors[0]
        shot = sct.grab(monitor)
        width, height = int(shot.width), int(shot.height)
        raw = bytes(shot.raw)  # BGRA rows
        # Convert BGRA -> RGBA in-place semantics (pure byte surgery).
        buf = bytearray(raw)
        for i in range(0, len(buf), 4):
            buf[i], buf[i + 2] = buf[i + 2], buf[i]
        if max_width and width > max_width:
            # Nearest-neighbor downscale rows/columns without Pillow.
            ratio = max_width / width
            new_w = max_width
            new_h = max(1, int(height * ratio))
            out = bytearray(new_w * new_h * 4)
            for y in range(new_h):
                src_y = min(height - 1, int(y / ratio))
                for x in range(new_w):
                    src_x = min(width - 1, int(x / ratio))
                    si = (src_y * width + src_x) * 4
                    di = (y * new_w + x) * 4
                    out[di:di + 4] = buf[si:si + 4]
            return new_w, new_h, bytes(out)
        return width, height, bytes(buf)


class ChangeGatedCapture:
    """Consent-gated, privacy-masked capture with SHA-256 change gating."""

    def __init__(self, cfg: EyesConfig | None = None, *,
                 grab_fn=None, windows_fn=None) -> None:
        self.cfg = cfg or load_config()
        self.mask = PrivacyMask(self.cfg.excluded_apps)
        self._grab_fn = grab_fn
        self._windows_fn = windows_fn
        self._last_sha256: str | None = None

    def list_windows(self) -> list:
        if self._windows_fn is not None:
            return list(self._windows_fn())
        return []

    def _grab(self) -> tuple:
        if self._grab_fn is not None:
            return self._grab_fn()
        return _grab_mss(int(self.cfg.max_width))

    def capture(self) -> ScreenFrame:
        """Capture one frame — raises ConsentRequiredError before consent,
        omits pixel data entirely when the active window is excluded."""
        require_consent(self.cfg)
        windows = self.list_windows()
        active = windows[0] if windows else None
        active_excluded = bool(active) and self.mask.is_excluded(active)

        width, height, rgba = self._grab()
        masked_windows: list = []
        if active_excluded:
            # The active window is sensitive: the frame carries metadata only,
            # never a single pixel.
            data = None
            digest_bytes = b""
            masked_windows.append(active.to_dict() if isinstance(active, WindowInfo) else dict(active))
        else:
            excluded_bounds = []
            for win in windows:
                if self.mask.is_excluded(win):
                    bounds = win.bounds if isinstance(win, WindowInfo) else tuple(win.get("bounds", (0, 0, 0, 0)))
                    excluded_bounds.append(bounds)
                    masked_windows.append(win.to_dict() if isinstance(win, WindowInfo) else dict(win))
            data = self.mask.mask_regions(rgba, width, height, excluded_bounds) if excluded_bounds else rgba
            digest_bytes = data

        sha = hashlib.sha256(digest_bytes).hexdigest()
        return ScreenFrame(
            frame_id=uuid.uuid4().hex[:16],
            ts=time.time(),
            width=width,
            height=height,
            sha256=sha,
            bytes_len=len(data or b""),
            active_window=(active.to_dict() if isinstance(active, WindowInfo)
                           else dict(active) if active else None),
            masked_windows=masked_windows,
            data=data,
        )

    def capture_delta(self) -> ScreenFrame | None:
        """Capture only when the pixels changed — zero duplicate emissions
        on a static desktop."""
        frame = self.capture()
        if frame.sha256 == self._last_sha256:
            return None
        self._last_sha256 = frame.sha256
        return frame

    def reset_gate(self) -> None:
        self._last_sha256 = None


# --- ephemeral artifacts ------------------------------------------------------

def write_artifact(frame: ScreenFrame, directory: Path | None = None) -> Path | None:
    """Persist frame bytes ephemerally — never a surveillance archive.
    Returns None when the frame was omitted (excluded active window)."""
    if frame.data is None:
        return None
    target_dir = directory or artifacts_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{frame.frame_id}.raw"
    path.write_bytes(frame.data)
    try:
        os.chmod(path, 0o600)
    except OSError:  # pragma: no cover - Windows ACLs differ
        pass
    return path


def prune_expired_artifacts(directory: Path, ttl_s: float, *, now: float | None = None) -> int:
    """Delete frame artifacts older than ttl_s. Returns the removal count."""
    now = time.time() if now is None else now
    removed = 0
    try:
        entries = list(Path(directory).iterdir())
    except OSError:
        return 0
    for entry in entries:
        if not entry.is_file():
            continue
        try:
            age = now - entry.stat().st_mtime
        except OSError:
            continue
        if age > ttl_s:
            try:
                entry.unlink()
                removed += 1
            except OSError:
                pass
    return removed
