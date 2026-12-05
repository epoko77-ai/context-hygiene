# Changelog

All notable changes to `context-hygiene` will be documented in this file.

## [0.2.0] - 2026-12-05

### Added
- **`context-hygiene scan`**: New one-command hero workflow combining multi-agent `audit` + Turn-1 `xray` into a shareable one-screen ASCII scorecard with visual waste-driver bars and conservative savings estimates.
- **Zero-call External MCP Connector X-Ray**: Detects unused MCP prefixes in `deferred_tools_delta` (0 invocations over the lookback window) and tells you which connectors to toggle off in the Claude app.
- **Codex Remote Plugin Skill Pack Detector**: Groups skills loaded from `~/.codex/plugins/cache` by pack so you can disable unused remote packs in the Codex app.
- **Copy-Paste Personalized `apply` Generator**: Automatically emits tailored `--disable-plugin` and `--keep-plugin-in` flags (both `--dry-run` preview and ready-to-run `apply`) at the end of `scan` and `xray`.
- **`report.py` + expanded unit tests** (`tests/test_report.py`, extended `tests/test_xray.py`).

## [0.1.0] - 2026-12-05

### Added
- Initial release with `audit`, `xray`, `apply`, `rollback`, `restore`, `status`, `hook`, and `install-skill`.
- Non-blocking `H9-01` session boundary guard with `transcript_path` tail fallback.
- External symlink protection (`~/.gemini/skills`, `~/.agents/skills`, `~/.codex/skills`) and 1-command byte-for-byte rollback.
