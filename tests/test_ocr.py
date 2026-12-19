"""OCR bridge tests — lazy engine, structured output, loud failure."""
from __future__ import annotations

import sys

import pytest

from agents_eyes.ocr import OcrBox, OcrResult, VisionOcrBridge, _boxes_from_rapidocr


def test_injected_engine_dict_shape(tmp_path):
    image = tmp_path / "shot.png"
    image.write_bytes(b"\x89PNG fake")
    bridge = VisionOcrBridge(engine_fn=lambda _img: {
        "text": "hello world",
        "boxes": [{"text": "hello", "confidence": 0.98, "bounds": (1, 2, 30, 10)}],
        "backend": "mock",
    })
    result = bridge.run(image)
    assert result.text == "hello world"
    assert result.boxes[0].text == "hello"
    assert result.boxes[0].bounds == (1, 2, 30, 10)
    assert result.backend == "mock"
    assert result.duration_ms >= 0


def test_injected_engine_rapidocr_rows(tmp_path):
    rows = [
        ([[0, 0], [40, 0], [40, 12], [0, 12]], "first", 0.91),
        ([[0, 20], [50, 20], [50, 34], [0, 34]], "second", 0.87),
    ]
    bridge = VisionOcrBridge(engine_fn=lambda _img: (rows, 0.05))
    result = bridge.run(tmp_path / "x.png")
    assert result.text == "first\nsecond"
    assert len(result.boxes) == 2
    assert result.boxes[0].bounds == (0, 0, 40, 12)
    assert result.boxes[1].confidence == pytest.approx(0.87)


def test_result_passthrough(tmp_path):
    ready = OcrResult(text="done", boxes=[OcrBox("done", 1.0, (0, 0, 5, 5))], duration_ms=7)
    bridge = VisionOcrBridge(engine_fn=lambda _img: ready)
    result = bridge.run(tmp_path / "x.png")
    assert result.text == "done"
    assert result.duration_ms == 7


def test_boxes_from_rapidocr_tolerates_garbage():
    assert _boxes_from_rapidocr(None) == []
    assert _boxes_from_rapidocr([("garbage",)]) == []
    boxes = _boxes_from_rapidocr([([[5, 5], [25, 5], [25, 15], [5, 15]], "ok", 0.5)])
    assert boxes[0].bounds == (5, 5, 20, 10)


def test_missing_engine_fails_loudly_without_rapidocr(tmp_path, monkeypatch):
    if "rapidocr_onnxruntime" in sys.modules:
        monkeypatch.delitem(sys.modules, "rapidocr_onnxruntime")
    real_import = __import__

    def fake_import(name, *args, **kwargs):
        if name == "rapidocr_onnxruntime":
            raise ImportError("No module named 'rapidocr_onnxruntime'")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr("builtins.__import__", fake_import)
    bridge = VisionOcrBridge()
    with pytest.raises(RuntimeError) as excinfo:
        bridge.run(tmp_path / "x.png")
    assert "pip install agents-eyes[ocr]" in str(excinfo.value)


def test_screen_ocr_payload_shape(tmp_path):
    bridge = VisionOcrBridge(engine_fn=lambda _img: {"text": "ui text", "boxes": []})
    payload = bridge.screen_ocr_payload(tmp_path / "x.png", frame_id="f1")
    assert payload["topic"] == "screen.ocr"
    assert payload["frame_id"] == "f1"
    assert payload["text"] == "ui text"
    assert payload["backend"] == "rapidocr-onnxruntime"


def test_ocr_result_to_dict():
    result = OcrResult(text="t", boxes=[OcrBox("t", 0.95555, (1, 1, 2, 2))], duration_ms=3)
    out = result.to_dict()
    assert out["boxes"][0]["confidence"] == 0.9556
    assert out["boxes"][0]["bounds"] == [1, 1, 2, 2]
