# agents-eyes

Eyes for AI coding agents: a **strictly read-only** visual perception feeler
for the Lolaplex suite — sibling to [`agents-voice`](https://github.com/Lolaplex/agents-voice)
(the mouth) and [`agents-ears`](https://github.com/Lolaplex/agents-ears) (the ears).

## Hard invariants

- **Read-only, always.** Zero mouse/keyboard mutation APIs anywhere in the
  package. Every CLI verb reports `side_effects: "read-only"` in the
  `--help-json` contract.
- **Consent first.** No frame is ever captured before explicit consent is
  granted (`agents-eyes consent --grant`) — the capture path fails closed
  with `ConsentRequiredError`.
- **Privacy mask before RAM/IPC/storage.** Password managers, banking apps,
  messengers and private-browsing windows are excluded by default; excluded
  regions are masked solid black *before* a frame enters memory, and an
  excluded active window omits the frame entirely.
- **Zero heavy required dependencies.** Pure stdlib core +
  `agents-workspace`. `mss`/`Pillow` (capture), `rapidocr-onnxruntime` (OCR)
  and `mcp` are optional extras — the core installs and tests clean on a
  bare Ubuntu Python 3.12 runner.

## Install

```bash
pip install agents-eyes            # core (read-only contracts, CLI, MCP shim)
pip install agents-eyes[capture]   # live screen capture via mss
pip install agents-eyes[ocr]       # OCR via rapidocr-onnxruntime
pip install agents-eyes[mcp]       # FastMCP transport extra
```

## CLI

```bash
agents-eyes status                 # readiness probe
agents-eyes consent                # inspect consent state
agents-eyes consent --grant --scope host   # explicit opt-in
agents-eyes consent --revoke       # back to fail-closed
agents-eyes capture                # one change-gated frame (metadata + artifact path)
agents-eyes a11y                   # accessibility tree of the focused window
agents-eyes ocr image.png          # OCR one image
agents-eyes privacy --title X --app Y      # check the exclusion list
agents-eyes serve                  # FastMCP server
```

Every verb is a read-only probe: `python -m agents_eyes --help-json`.

## MCP tools

`eyes_status`, `eyes_capture`, `eyes_a11y_tree`, `eyes_ocr`,
`eyes_privacy_check` — all strictly read-only.

## Configuration

`<host>/eyes.json` (`AGENTS_EYES_CONFIG` override, fallback
`~/.agents/eyes.json`):

```json
{
  "consent_granted": false,
  "consent_scope": "",
  "excluded_apps": ["1password", "bitwarden", "..."],
  "max_width": 1280,
  "artifact_ttl_s": 300,
  "change_threshold": 0.0
}
```

## Platform drivers

| OS      | capture                       | accessibility |
| ------- | ----------------------------- | ------------- |
| Windows | DXGI / Windows.Graphics.Capture (WGC) | UI Automation |
| macOS   | ScreenCaptureKit              | AXUIElement   |
| Linux   | xdg-desktop-portal / XShm     | AT-SPI2       |

Live capture uses `mss` when the `capture` extra is installed; every driver
touchpoint is injectable (`grab_fn`, `provider_fn`, `engine_fn`) so tests
are deterministic on any OS.
