# context-hygiene

> **Cut prompt-cache waste across Claude Code, Codex, and Antigravity without downgrading models — via Turn-1 X-ray, safe archival, non-blocking hooks, and 1-command rollback.**

**English** · [한국어](README.ko.md)

[![CI](https://github.com/epoko77-ai/context-hygiene/actions/workflows/ci.yml/badge.svg)](https://github.com/epoko77-ai/context-hygiene/actions/workflows/ci.yml)
[![Python 3.9+](https://img.shields.io/badge/python-3.9+-blue.svg)](https://www.python.org/downloads/)
[![Dependencies: Zero](https://img.shields.io/badge/dependencies-zero-brightgreen.svg)](#quickstart)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

---

## Why This Exists

Prompt cache hit rates of 95%+ are **not** the bug—cached reads are ~90% cheaper than uncached input. The real cost explosion comes from:

1. **Turn-1 Context Bloat**: Unused global skills, custom agents, MCP connectors, and heavy plugins silently re-read on every single API turn.
2. **$O(N^2)$ Ultra-Long Sessions**: Running 250–2,000 tool calls at 400K–960K context multiplies every stray kilobyte by hundreds of turns.
3. **The Heavy-Skill Paradox**: Ironically, verbose "token-saving" `SKILL.md` files add to the exact Turn-1 bloat they claim to solve.

`context-hygiene` cuts prompt-cache reads with **zero model downgrades** and **zero lossy auto-compaction**:

- **Zero-dependency Python 3.9+ CLI** — 100% offline, 0 LLM calls.
- **Multi-Agent Audit** — aggregates Claude Code, Codex CLI, and Antigravity (`agy`) local logs with streaming deduplication and counter-reset handling.
- **Turn-1 Payload X-Ray** — cross-references what is loaded on Turn 1 (`deferred_tools_delta`, skills, agents, plugins, `MEMORY.md`) against actual `Skill` / `Agent` / `MCP` invocations.
- **Safe Archival + External Symlink Protection** — moves 0-call globals to an archive (never deletes) while strictly protecting any skill referenced by symlinks in `~/.gemini/skills`, `~/.agents/skills`, or `~/.codex/skills`.
- **Project-Local Plugin Scoping** — disable noisy global plugins while keeping them enabled locally in matching projects (`--keep-plugin-in`).
- **Non-Blocking Session Boundary Guard (`H9-01`)** — emits a single `stderr` advisory per session (`calls >= 150` or `ctx >= 350K`), with `transcript_path` tail fallback when no custom `statusLine` exists.
- **Ultra-Light 6-Line Common Rules** — consistent lossless hygiene rules across Claude Code (`CLAUDE.md`), Codex (`AGENTS.md`), and Antigravity (`GEMINI.md`).
- **1-Command 100% Rollback** — every `apply` captures a full timestamped snapshot before touching anything.

---

## Comparison

| Feature | `ccusage`-style trackers | Pure `SKILL.md` skills | `context-hygiene` |
|---|---|---|---|
| Multi-agent log audit (Claude + Codex + `agy`) | Partial | No | **Yes** |
| Turn-1 payload X-ray (0-call vs active) | No | No | **Yes** |
| Safe archive + external symlink protection | No | No | **Yes** |
| Non-blocking boundary hook (0 context cost) | No | No | **Yes** |
| Adds Turn-1 overhead itself | None | High | **~63 tok wrapper** |
| 1-command byte-for-byte rollback | N/A | N/A | **Yes** |

---

## Quickstart

```bash
# Install directly from GitHub (Python >= 3.9, zero external dependencies)
pipx install git+https://github.com/epoko77-ai/context-hygiene.git

# Or clone and run / install editable
git clone https://github.com/epoko77-ai/context-hygiene.git
cd context-hygiene
pipx install -e .
# Or run without installing:
python3 -m context_hygiene --help
```

---

## CLI Commands

### 1. Audit token & prompt-cache usage (read-only)
```bash
context-hygiene audit --days 30
context-hygiene audit --since 2026-11-01 --json
```

### 2. X-ray Turn-1 bloat & 0-call globals (read-only)
```bash
context-hygiene xray --days 30
```

### 3. Preview changes before touching disk (`--dry-run`)
```bash
context-hygiene apply --dry-run
```

### 4. Apply safely (automatic pre-change snapshot)
```bash
context-hygiene apply --lang en \
  --disable-plugin some-heavy-plugin@marketplace \
  --keep-plugin-in ~/my-matching-project
```

### 5. Install the ultra-thin skill wrapper (optional)
```bash
context-hygiene install-skill --agents claude,codex,agy
```

### 6. Rollback, restore, or inspect anytime
```bash
context-hygiene rollback latest
context-hygiene restore --skill <skill-name>
context-hygiene restore --agent <agent-name>
context-hygiene status
```

---

## Safety Guarantees

1. **No model downgrades or forced compaction**: Never alters your model tier, reasoning effort, or verification steps.
2. **Never deletes files**: Unused skills and agents are moved to `~/.claude/skills-archive/` and `~/.claude/agents-archive/` and logged in `~/.ai-rules/backups/<timestamp>/manifest.json`.
3. **External symlink protection**: Any skill targeted by a symlink in `~/.gemini/skills`, `~/.agents/skills`, or `~/.codex/skills` is automatically protected from archiving.
4. **Non-blocking hooks**: Always exits `0` and writes advisories strictly to `stderr`.

---

## Project Structure

```text
context-hygiene/
├── context_hygiene/
│   ├── audit.py       # Multi-agent log aggregator (Claude Code, Codex, Antigravity)
│   ├── xray.py        # Turn-1 payload X-ray & 0-call detector
│   ├── control.py     # Snapshot backup, apply, rollback, restore, skill installer
│   ├── hook.py        # Non-blocking H9-01 boundary guard + transcript tail fallback
│   ├── utils.py       # Home resolution, token estimator, symlink guards
│   └── cli.py         # Unified CLI entrypoint
├── rules/             # 6-line lossless context hygiene rules (en / ko)
├── skill/SKILL.md     # ~63-token thin on-demand wrapper
├── tests/             # Isolated unittest suite (zero $HOME side effects)
└── pyproject.toml
```

---

## License

MIT — see [LICENSE](LICENSE).
