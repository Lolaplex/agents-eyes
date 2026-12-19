# AGENTS.md — agents-eyes Developer Guidelines

## Architecture Principles

- **Eyes for Coding Agents**: strictly read-only visual perception plane
  (screen capture, privacy mask, accessibility tree, OCR) as MCP server and
  CLI. Sibling to agents-voice (the mouth) and agents-ears (the ears).
- **READ-ONLY, absolutely**: zero mouse/keyboard/window mutation APIs
  anywhere in the package. Every CLI verb reports
  `side_effects: "read-only"` in the `--help-json` contract. Never add an
  input-injection, window-management, or clipboard-write path.
- **Consent fails closed**: `require_consent(cfg)` raises
  `ConsentRequiredError` before the first frame unless
  `consent_granted` is explicitly set. No implicit consent.
- **Privacy mask before memory**: excluded apps (password managers,
  banking, messengers, private browsing) are masked/omitted BEFORE a frame
  enters RAM/IPC/storage. The default exclusion list is mandatory — users
  may extend it, never weaken it silently.
- **Zero Heavy Dependencies**: pure Python standard library core
  + `agents-workspace>=0.3.0,<1`. `mss`, `Pillow`,
  `rapidocr-onnxruntime`, `mcp` are optional extras — the core installs and
  tests clean on a bare Ubuntu Python 3.12 CI runner.
- **Loud failure, never silent degradation**: capture without consent,
  capture without the `capture` extra, or OCR without the `ocr` extra
  raises a clear error naming the exact remediation. No stub fallbacks.
- **Deterministic tests**: every OS/hardware/ML touchpoint has an
  injectable callable (`grab_fn`, `provider_fn`, `engine_fn`,
  `windows_fn`). CI never touches a real display server or model file.
- **Local configuration**: `<host>/eyes.json` via `agents-workspace`,
  `AGENTS_EYES_CONFIG` override, fallback `~/.agents/eyes.json`. Artifacts
  are ephemeral with TTL pruning — never a surveillance archive.

## Commands

- Tests: `python -m pytest -q`
- Contract: `python -m agents_eyes --help-json`
- Status: `python -m agents_eyes status`
- Consent: `python -m agents_eyes consent [--grant --scope host|--revoke]`
- Capture: `python -m agents_eyes capture`
- A11y tree: `python -m agents_eyes a11y`
- OCR: `python -m agents_eyes ocr image.png`
- Privacy check: `python -m agents_eyes privacy --title X --app Y`
- FastMCP: `python -m agents_eyes serve`

## MCP Tools

- `eyes_status`, `eyes_capture`, `eyes_a11y_tree`, `eyes_ocr`,
  `eyes_privacy_check` — all strictly read-only.

## Git

Base branch: `dev`. PRs target `dev`; never push directly to `dev` or `main`.
