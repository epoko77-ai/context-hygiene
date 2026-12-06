# Changelog

All notable changes to `context-hygiene` will be documented in this file.

## [0.2.1] - 2026-12-06

### Fixed
- **Rollback after a failed `apply` on installed copies.** The 0.2.0 wheel did not ship `rules/` or `skill/SKILL.md`. On a `pip`/`uvx` install, `apply` archived zero-call skills and agents, then raised `FileNotFoundError` while loading the rule text. It exited before writing the manifest, so `rollback latest` restored nothing and archived items had to be brought back one by one with `restore`. Fixes:
  - Rules and `SKILL.md` are now bundled in the wheel (`context_hygiene/_data/`). This also fixes `install-skill` on installed copies.
  - `apply` (including `--dry-run`) loads the rule text and parses `settings.json` and any `--keep-plugin-in` project settings *before* backing up or moving anything. A broken install or an unparsable settings file now aborts with zero changes.
  - Each skill or agent move is written to the snapshot manifest *before* it happens. A crash at any later point still leaves a manifest that `rollback latest` can fully undo.
- **Shared rule file is now covered by rollback.** `apply` writes `~/.ai-rules/context-hygiene.md` but never backed it up. `rollback` therefore left it behind, and a pre-existing custom file was overwritten with no way back. It is now part of every snapshot: rollback restores the previous contents byte-for-byte, or removes the file if `apply` created it.
- CI now builds the wheel, installs it in a clean venv, and runs an `apply -> rollback latest` smoke test (`tests/smoke_installed.py`) against the installed copy.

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
