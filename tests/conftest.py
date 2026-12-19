from __future__ import annotations

import pytest

from agents_eyes.config import EyesConfig


@pytest.fixture(autouse=True)
def isolated_host(tmp_path, monkeypatch):
    """Every test runs against a throwaway host dir and config/artifact paths."""
    host = tmp_path / "host"
    monkeypatch.setenv("AGENTS_HOST_DIR", str(host))
    monkeypatch.setenv("AGENTS_EYES_CONFIG", str(tmp_path / "eyes.json"))
    monkeypatch.setenv("AGENTS_EYES_ARTIFACTS", str(tmp_path / "frames"))
    yield tmp_path


@pytest.fixture
def consenting_cfg() -> EyesConfig:
    return EyesConfig(consent_granted=True, consent_scope="host")


def solid_rgba(width: int, height: int, rgba: tuple = (255, 0, 0, 255)) -> bytes:
    """Solid-color RGBA buffer for synthetic frames."""
    px = bytes(rgba)
    return px * (width * height)
