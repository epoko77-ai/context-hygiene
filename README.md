# context-hygiene

> **Cut prompt-cache waste across Claude Code, Codex, and Antigravity without downgrading models — via Turn-1 X-ray, safe archival, non-blocking hooks, and 1-command rollback.**

**English** · [한국어](README.ko.md)

[![CI](https://github.com/epoko77-ai/context-hygiene/actions/workflows/ci.yml/badge.svg)](https://github.com/epoko77-ai/context-hygiene/actions/workflows/ci.yml)
[![Python 3.9+](https://img.shields.io/badge/python-3.9+-blue.svg)](https://www.python.org/downloads/)
[![Dependencies: Zero](https://img.shields.io/badge/dependencies-zero-brightgreen.svg)](#10-second-read-only-scan-no-install)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

<p align="center">
  <img src="assets/demo.gif" alt="context-hygiene 24s demo" width="840" />
  <br />
  <sub>24s walkthrough · <a href="https://github.com/epoko77-ai/context-hygiene/releases/tag/v0.2.0">Download 1080p MP4 from v0.2.0 Release</a></sub>
</p>

---

## 10-Second Read-Only Scan (No Install)

Run one command to X-ray your last 30 days across **Claude Code, Codex CLI, and Antigravity (`agy`)**—measuring both long-session drift and Turn-1 bloat *(first-turn baseline overhead: unused skills, plugins, and MCP tool schemas loaded before your very first message)*:

```bash
uvx --from git+https://github.com/epoko77-ai/context-hygiene.git context-hygiene scan --days 30
```

Example output (real multi-agent environment, project names anonymized):

```text
╭──────────────────────────────────────────────────────────────────────────╮
│ CONTEXT HYGIENE SCAN (since 2026-11-01) — Zero Model Downgrade           │
├──────────────────────────────────────────────────────────────────────────┤
│ Total: 36,136,630,549 (36.14B) | Cache Read: 96.3% | Out: 217.7M         │
│ Agents: Claude 22.30B | Codex 10.25B | agy 3.58B                         │
├──────────────────────────────────────────────────────────────────────────┤
│ WASTE DRIVER 1: O(N^2) Ultra-Long Sessions (251+ calls)                  │
│   ███████████░░░░░░░  60.9% of Claude cache (44 sessions)                │
│ WASTE DRIVER 2: Turn-1 Static Bloat (0-call globals & heavy plugins)     │
│   ██████████████████  73.5% of Turn-1 median (51,865 tok)                │
│   0-call skills: 32 (~6,502t) | 0-call agents: 32 (~2,713t)              │
│   Heavy/0-call plugins ON: 2 (~29,670t + tools)                          │
│   0-call MCP connectors : 7 (45 tools) -> disable in app UI              │
│   Codex remote skill packs: 7 packs (33 skills)                          │
│   Project MEMORY (kept) : max ~7,108t (my-media-project)                 │
├──────────────────────────────────────────────────────────────────────────┤
│ EST. CONSERVATIVE SAVINGS: ~13.6B (37.7% of total)                       │
│   Zero model downgrade | Zero lossy auto-compact | 100% rollback         │
╰──────────────────────────────────────────────────────────────────────────╯

Next Step (copy-paste):
  Preview : context-hygiene apply --dry-run --disable-plugin vercel-plugin@vercel-vercel-plugin --keep-plugin-in ~/my-web-app
  Apply   : context-hygiene apply --disable-plugin vercel-plugin@vercel-vercel-plugin --keep-plugin-in ~/my-web-app
  Rollback: context-hygiene rollback latest
  Manual  : Disable 0-call MCPs in Claude -> Settings -> Connectors: demo_server(13), ...
```

---

## Why This Exists

Prompt cache hit rates of 95%+ are **not** the bug—cached reads are ~90% cheaper than uncached input. The real cost explosion comes from:

1. **Turn-1 Context Bloat** *(first-turn baseline overhead — everything loaded into the model's context before you even send your first prompt)*: Unused global skills, custom agents, MCP connectors, and heavy plugins silently re-read on every single API turn.
2. **$O(N^2)$ Ultra-Long Sessions**: Running 250–2,000 tool calls at 400K–960K context multiplies every stray kilobyte by hundreds of turns.
3. **The Heavy-Skill Paradox**: Ironically, verbose "token-saving" `SKILL.md` files add to the exact Turn-1 bloat *(first-turn baseline weight)* they claim to solve.

`context-hygiene` is a **practical, deterministic power-user utility** (zero LLM calls, zero external dependencies) that isolates those bottlenecks while preserving 100% of your model quality:

- **One-Screen `scan` Scorecard** — combines multi-agent `audit` + Turn-1 `xray` + tailored copy-paste `apply` flags in a single command.
- **Zero-Call MCP & Codex Remote Plugin X-Ray** — highlights unused external MCP connectors and Codex remote skill packs so you know exactly what to toggle off in app settings.
- **Safe Archival + External Symlink Protection** — moves 0-call globals to an archive (never deletes) while strictly protecting any skill referenced by symlinks in `~/.gemini/skills`, `~/.agents/skills`, or `~/.codex/skills`.
- **Project-Local Plugin Scoping** — disable noisy global plugins while keeping them enabled locally in matching projects (`--keep-plugin-in`).
- **Non-Blocking Session Boundary Guard (`H9-01`)** — emits a single `stderr` advisory per session (`calls >= 150` or `ctx >= 350K`), with `transcript_path` tail fallback when no custom `statusLine` exists.
- **Ultra-Light 6-Line Common Rules** — consistent lossless hygiene rules across Claude Code (`CLAUDE.md`), Codex (`AGENTS.md`), and Antigravity (`GEMINI.md`).
- **1-Command 100% Rollback** — every `apply` captures a full timestamped snapshot before touching anything.

---

## What It Does NOT Do & Honest Scope

- **Never truncates, summarizes, or auto-compacts active conversations**: Unlike context compressors, `context-hygiene` never cuts or rewrites your in-flight reasoning, changed files, or edge-case decisions. It only removes empirically **0-call** global clutter, scopes noisy plugins to matching projects, and nudges you once per session to start fresh at natural task boundaries.
- **Never downgrades models or reduces reasoning effort**: You keep your exact model tier and verification workflow.
- **API vs. Subscription Plans**: On pay-as-you-go API billing, trimming Turn-1 bloat and $O(N^2)$ sessions reduces direct input/cache-read spend. On fixed-tier subscriptions, provider quota formulas are opaque and output tokens/turn count also weigh heavily—still, cutting 30K–45K of unused Turn-1 schemas lowers `cache_creation` overhead, improves Turn-1 latency, and prevents accidental skill misfires.
- **How to measure real impact**: Evaluate over 1–2 weeks by comparing **net tokens per completed task** and checking your **restore/rollback rate** (`context-hygiene status`) rather than raw Turn-1 shrinkage alone.

---

## Comparison

| Feature | `ccusage`-style trackers | Pure `SKILL.md` skills | `context-hygiene` |
|---|---|---|---|
| Multi-agent log audit (Claude + Codex + `agy`) | Partial | No | **Yes** |
| Turn-1 payload X-ray (0-call skills, agents, plugins, MCPs) | No | No | **Yes** |
| Copy-paste personalized `apply` generator | No | No | **Yes** |
| Safe archive + external symlink protection | No | No | **Yes** |
| Non-blocking boundary hook (0 context cost) | No | No | **Yes** |
| Adds Turn-1 overhead itself *(extra prompt weight on every first turn)* | None | High | **~63 tok wrapper** |
| 1-command byte-for-byte rollback | N/A | N/A | **Yes** |

---

## Quickstart & CLI Commands

```bash
# Install permanently from GitHub (Python >= 3.9, zero dependencies)
pipx install git+https://github.com/epoko77-ai/context-hygiene.git

# Or run without installing via pipx / uvx:
uvx --from git+https://github.com/epoko77-ai/context-hygiene.git context-hygiene scan --days 30
pipx run --spec git+https://github.com/epoko77-ai/context-hygiene.git context-hygiene scan --days 30
```

```bash
context-hygiene scan --days 30           # One-screen scorecard + suggested apply cmd (read-only)
context-hygiene audit --days 30          # Detailed multi-agent token breakdown (read-only)
context-hygiene xray --days 30           # Detailed Turn-1 bloat, plugins, MCPs, Codex packs (read-only)
context-hygiene apply --dry-run          # Preview changes before touching disk
context-hygiene apply --lang en \        # Apply safely with automatic pre-change backup
  --disable-plugin some-heavy-plugin@marketplace \
  --keep-plugin-in ~/my-matching-project
context-hygiene install-skill --agents claude,codex,agy  # Optional ~63-tok wrapper
context-hygiene rollback latest          # 1-command full byte-for-byte restore
context-hygiene restore --skill <name>   # Restore a single archived skill
context-hygiene restore --agent <name>   # Restore a single archived agent
context-hygiene status                   # Inspect active/archived counts, snapshots, symlinks
```

---

## Project Structure

```text
context-hygiene/
├── context_hygiene/
│   ├── audit.py       # Multi-agent log aggregator (Claude Code, Codex, Antigravity)
│   ├── xray.py        # Turn-1 X-ray, 0-call MCP/Codex detector & apply cmd generator
│   ├── report.py      # Shareable ASCII scorecard renderer (`scan`)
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
