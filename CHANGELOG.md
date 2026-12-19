# Changelog

## 0.1.0 (unreleased)

- Initial scaffold: strictly read-only visual perception feeler.
- `EyesConfig` at `<host>/eyes.json` with explicit consent gate
  (`ConsentRequiredError` fail-closed) and mandatory default privacy
  exclusion list (password managers, banking, messengers, private browsing).
- `PrivacyMask` — exclusion filtering and solid-black region masking before
  frames enter RAM/IPC/storage.
- `ChangeGatedCapture` — SHA-256 change gating (0 duplicate emissions on a
  static desktop), ephemeral artifact writer with TTL pruning, cross-OS
  driver metadata (DXGI/WGC, ScreenCaptureKit, xdg-desktop-portal/XShm),
  optional `mss` runtime or injectable `grab_fn`.
- `AccessibilityReader` — cross-OS driver interface (UIA / AXUIElement /
  AT-SPI2) with privacy filtering and compact JSON tree serialization.
- `VisionOcrBridge` — lazy `rapidocr-onnxruntime` wrapper with structured
  `screen.ocr` payloads and loud install hint.
- CLI (`status`, `capture`, `a11y`, `ocr`, `privacy`, `consent`, `serve`)
  with `--help-json` contract reporting `side_effects: "read-only"` on
  every verb.
- FastMCP server: `eyes_status`, `eyes_capture`, `eyes_a11y_tree`,
  `eyes_ocr`, `eyes_privacy_check`.
