"""OCR bridge for agents-eyes — lazy rapidocr wrapper with structured output."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class OcrBox:
    text: str
    confidence: float
    bounds: tuple = (0, 0, 0, 0)  # (x, y, width, height)

    def to_dict(self) -> dict:
        return {
            "text": self.text,
            "confidence": round(float(self.confidence), 4),
            "bounds": list(self.bounds),
        }


@dataclass
class OcrResult:
    text: str
    boxes: list = field(default_factory=list)
    duration_ms: int = 0
    backend: str = "rapidocr-onnxruntime"

    def to_dict(self) -> dict:
        return {
            "text": self.text,
            "boxes": [b.to_dict() if isinstance(b, OcrBox) else dict(b) for b in self.boxes],
            "duration_ms": self.duration_ms,
            "backend": self.backend,
        }


def _boxes_from_rapidocr(rows) -> list:
    """Normalize rapidocr output rows [[points, text, confidence], ...]."""
    boxes = []
    for row in rows or []:
        try:
            points, text, confidence = row[0], str(row[1]), float(row[2])
        except (TypeError, IndexError, ValueError):
            continue
        try:
            xs = [float(p[0]) for p in points]
            ys = [float(p[1]) for p in points]
            bounds = (int(min(xs)), int(min(ys)),
                      int(max(xs) - min(xs)), int(max(ys) - min(ys)))
        except (TypeError, IndexError, ValueError):
            bounds = (0, 0, 0, 0)
        boxes.append(OcrBox(text=text, confidence=confidence, bounds=bounds))
    return boxes


class VisionOcrBridge:
    """Lazily wraps rapidocr_onnxruntime — or an injected ``engine_fn``
    returning either rapidocr-shaped rows or a ready ``OcrResult``/dict."""

    def __init__(self, *, engine_fn=None) -> None:
        self._engine_fn = engine_fn

    def _engine(self):
        if self._engine_fn is not None:
            return self._engine_fn
        try:
            from rapidocr_onnxruntime import RapidOCR
        except ImportError as exc:
            raise RuntimeError(
                "OCR requires the ocr extra — pip install agents-eyes[ocr]"
            ) from exc
        engine = RapidOCR()
        return lambda image: engine(str(image))

    def run(self, image) -> OcrResult:
        path = Path(image) if not isinstance(image, (bytes, bytearray)) else image
        engine = self._engine()
        started = time.perf_counter()
        raw = engine(path)
        duration_ms = int((time.perf_counter() - started) * 1000)
        if isinstance(raw, OcrResult):
            raw.duration_ms = raw.duration_ms or duration_ms
            return raw
        if isinstance(raw, dict):
            boxes = [b if isinstance(b, OcrBox) else OcrBox(
                text=str(b.get("text", "")),
                confidence=float(b.get("confidence", 0.0)),
                bounds=tuple(b.get("bounds", (0, 0, 0, 0))),
            ) for b in raw.get("boxes", [])]
            return OcrResult(
                text=str(raw.get("text", "")),
                boxes=boxes,
                duration_ms=duration_ms,
                backend=str(raw.get("backend", "rapidocr-onnxruntime")),
            )
        # rapidocr returns (rows, elapse) or rows directly.
        rows = raw[0] if isinstance(raw, tuple) else raw
        boxes = _boxes_from_rapidocr(rows)
        return OcrResult(
            text="\n".join(b.text for b in boxes if b.text.strip()),
            boxes=boxes,
            duration_ms=duration_ms,
        )

    def screen_ocr_payload(self, image, *, frame_id: str = "") -> dict:
        """Structured screen.ocr payload for the perception plane."""
        result = self.run(image)
        return {
            "topic": "screen.ocr",
            "frame_id": frame_id,
            **result.to_dict(),
        }
