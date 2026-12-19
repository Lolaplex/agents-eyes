"""Capture tests — consent gate, privacy masking, change gating, artifacts."""
from __future__ import annotations

import os
import time

import pytest

from agents_eyes.capture import (
    ChangeGatedCapture,
    capture_backend,
    driver_info,
    prune_expired_artifacts,
    write_artifact,
)
from agents_eyes.config import EyesConfig
from agents_eyes.privacy import ConsentRequiredError, PrivacyMask, WindowInfo
from conftest import solid_rgba


def make_capture(cfg, frames, windows=None):
    """Capture driver over scripted raw frames and window lists."""
    queue = list(frames)
    state = {"windows": list(windows or [])}

    def grab_fn():
        return queue[min(len(queue) - 1, 0)] if len(queue) == 1 else queue.pop(0) if queue else frames[-1]

    def windows_fn():
        return list(state["windows"])

    cap = ChangeGatedCapture(cfg, grab_fn=grab_fn, windows_fn=windows_fn)
    return cap, state


class TestConsentGate:
    def test_capture_fails_closed_before_consent(self):
        cfg = EyesConfig(consent_granted=False)
        cap = ChangeGatedCapture(cfg, grab_fn=lambda: (2, 2, solid_rgba(2, 2)))
        with pytest.raises(ConsentRequiredError):
            cap.capture()

    def test_capture_delta_also_fails_closed(self):
        cfg = EyesConfig(consent_granted=False)
        cap = ChangeGatedCapture(cfg, grab_fn=lambda: (2, 2, solid_rgba(2, 2)))
        with pytest.raises(ConsentRequiredError):
            cap.capture_delta()

    def test_granted_consent_opens_capture(self, consenting_cfg):
        cap = ChangeGatedCapture(consenting_cfg, grab_fn=lambda: (2, 2, solid_rgba(2, 2)))
        frame = cap.capture()
        assert frame.width == 2 and frame.data is not None

    def test_error_message_names_the_remediation(self):
        try:
            raise ConsentRequiredError()
        except ConsentRequiredError as exc:
            assert "consent" in str(exc)
            assert "--grant" in str(exc)


class TestPrivacyMasking:
    def test_exclusion_matching_is_case_insensitive_substring(self):
        mask = PrivacyMask(["1password", "sparkasse"])
        assert mask.is_excluded(WindowInfo(title="1Password — Vault", app_name="1password.exe"))
        assert mask.is_excluded(WindowInfo(title="Online Banking", app_name="Sparkassen-App"))
        assert not mask.is_excluded(WindowInfo(title="main.py — code", app_name="code.exe"))

    def test_filter_windows_splits_ordered(self):
        mask = PrivacyMask(["signal"])
        windows = [
            WindowInfo(title="editor", app_name="code"),
            WindowInfo(title="chat", app_name="Signal"),
            WindowInfo(title="browser", app_name="firefox"),
        ]
        allowed, excluded = mask.filter_windows(windows)
        assert [w.app_name for w in allowed] == ["code", "firefox"]
        assert [w.app_name for w in excluded] == ["Signal"]

    def test_excluded_active_window_omits_frame_pixels(self, consenting_cfg):
        windows = [WindowInfo(title="1Password", app_name="1password.exe", bounds=(0, 0, 100, 100))]
        cap = ChangeGatedCapture(
            consenting_cfg,
            grab_fn=lambda: (4, 4, solid_rgba(4, 4)),
            windows_fn=lambda: windows,
        )
        frame = cap.capture()
        assert frame.data is None, "excluded active window must never contribute pixels"
        assert frame.bytes_len == 0
        assert frame.to_dict()["omitted"] is True
        assert frame.masked_windows, "the omission must be auditable"

    def test_excluded_region_masked_to_black(self, consenting_cfg):
        # 4x1 red image; a Sparkasse window covers the right half (x=2..3).
        windows = [
            WindowInfo(title="editor", app_name="code", bounds=(0, 0, 200, 200)),
            WindowInfo(title="Sparkasse banking", app_name="chrome", bounds=(2, 0, 2, 1)),
        ]
        raw = solid_rgba(4, 1, (255, 0, 0, 255))
        cap = ChangeGatedCapture(
            consenting_cfg,
            grab_fn=lambda: (4, 1, raw),
            windows_fn=lambda: windows,
        )
        frame = cap.capture()
        assert frame.data is not None
        px = frame.data
        # First two pixels stay red.
        assert px[0:3] == bytes([255, 0, 0])
        assert px[4:7] == bytes([255, 0, 0])
        # Masked region is solid black with opaque alpha.
        assert px[8:11] == bytes([0, 0, 0])
        assert px[12:15] == bytes([0, 0, 0])
        assert len(frame.masked_windows) == 1

    def test_mask_regions_bounds_clipping(self):
        mask = PrivacyMask([])
        raw = solid_rgba(2, 2, (10, 20, 30, 255))
        out = mask.mask_regions(raw, 2, 2, [(-5, -5, 100, 100)])
        # Everything black except alpha.
        assert out[0:3] == bytes([0, 0, 0])
        assert out[3] == 255


class TestChangeGating:
    def test_static_desktop_emits_zero_duplicates(self, consenting_cfg):
        frame_bytes = solid_rgba(4, 4)
        cap = ChangeGatedCapture(consenting_cfg, grab_fn=lambda: (4, 4, frame_bytes))
        first = cap.capture_delta()
        assert first is not None, "first frame always emits"
        emissions = 0
        for _ in range(5):
            if cap.capture_delta() is not None:
                emissions += 1
        assert emissions == 0, "static desktop produced duplicate emissions"

    def test_change_emits_delta_frame(self, consenting_cfg):
        frames = [solid_rgba(4, 4, (255, 0, 0, 255)), solid_rgba(4, 4, (0, 255, 0, 255))]
        state = {"idx": 0}

        def grab_fn():
            frame = frames[state["idx"]]
            return 4, 4, frame

        cap = ChangeGatedCapture(consenting_cfg, grab_fn=grab_fn)
        first = cap.capture_delta()
        assert first is not None
        assert cap.capture_delta() is None
        state["idx"] = 1
        second = cap.capture_delta()
        assert second is not None, "pixel change must emit a delta frame"
        assert second.sha256 != first.sha256

    def test_omitted_excluded_frames_gate_consistently(self, consenting_cfg):
        windows = [WindowInfo(title="1Password", app_name="1password", bounds=(0, 0, 10, 10))]
        cap = ChangeGatedCapture(
            consenting_cfg,
            grab_fn=lambda: (2, 2, solid_rgba(2, 2)),
            windows_fn=lambda: windows,
        )
        first = cap.capture_delta()
        assert first is not None and first.data is None
        assert cap.capture_delta() is None, "identical omissions must not re-emit"


class TestArtifacts:
    def test_write_and_prune_expired(self, consenting_cfg, tmp_path):
        cap = ChangeGatedCapture(consenting_cfg, grab_fn=lambda: (2, 2, solid_rgba(2, 2)))
        frame = cap.capture()
        target = tmp_path / "frames"
        path = write_artifact(frame, target)
        assert path is not None and path.exists()
        if os.name != "nt":
            assert oct(path.stat().st_mode & 0o777) == "0o600"
        # Fresh artifact survives pruning.
        assert prune_expired_artifacts(target, ttl_s=300) == 0
        # Age it beyond the TTL.
        old = time.time() - 400
        os.utime(path, (old, old))
        assert prune_expired_artifacts(target, ttl_s=300) == 1
        assert not path.exists()

    def test_omitted_frame_writes_no_artifact(self, consenting_cfg, tmp_path):
        windows = [WindowInfo(title="1Password", app_name="1password", bounds=(0, 0, 1, 1))]
        cap = ChangeGatedCapture(
            consenting_cfg,
            grab_fn=lambda: (2, 2, solid_rgba(2, 2)),
            windows_fn=lambda: windows,
        )
        frame = cap.capture()
        assert write_artifact(frame, tmp_path / "frames") is None

    def test_prune_missing_dir_is_zero(self, tmp_path):
        assert prune_expired_artifacts(tmp_path / "nope", 300) == 0


class TestDriverMetadata:
    def test_cross_os_driver_metadata(self):
        info = driver_info()
        assert info["platform"]
        assert info["capture"]
        assert info["runtime"] == "mss"

    def test_capture_backend_honest_without_extra(self):
        assert capture_backend() in ("mss", "unavailable")
