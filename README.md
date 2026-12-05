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

`context-hygiene` is a **practical, deterministic power-user utility** (zero LLM calls, zero external dependencies) that isolates those two bottlenecks while preserving 100% of your model quality:

- **Multi-Agent Audit** — parses local usage logs across Claude Code, Codex CLI, and Antigravity (`agy`) with streaming deduplication and counter-reset handling.
- **Turn-1 Payload X-Ray** — separates static schema bloat (`deferred_tools_delta`, skills, agents, plugins) from project memory (`MEMORY.md`), and cross-references against actual `Skill` / `Agent` / `MCP` invocations.
- **Safe Archival + External Symlink Protection** — moves 0-call globals to an archive (never deletes) while strictly protecting any skill referenced by symlinks in `~/.gemini/skills`, `~/.agents/skills`, or `~/.codex/skills`.
- **Project-Local Plugin Scoping** — disable noisy global plugins while keeping them enabled locally in matching projects (`--keep-plugin-in`).
- **Non-Blocking Session Boundary Guard (`H9-01`)** — emits a single `stderr` advisory per session (`calls >= 150` or `ctx >= 350K`), with `transcript_path` tail fallback when no custom `statusLine` exists.
- **Ultra-Light 6-Line Common Rules** — consistent lossless hygiene rules across Claude Code (`CLAUDE.md`), Codex (`AGENTS.md`), and Antigravity (`GEMINI.md`).
- **1-Command 100% Rollback** — every `apply` captures a full timestamped snapshot before touching anything.

---

## Sample Output (`audit` + `xray`)

Example output from a real multi-agent developer environment (project names anonymized):

```text
$ context-hygiene audit --days 30
=== Context Hygiene Audit (since 2026-11-01) ===
Grand Total: 36,136,630,549 (36.14B) | Cache Read: 34,791,714,413 (34.79B) (96.3%) | Output: 217,729,602 (217.7M)

- Claude Code: total=22,299,036,554 (22.30B) | cache_read=21,433,398,109 (21.43B) (96.1%) | out=119,851,058 (119.9M) | sessions=2,071 calls=76,608
    Turn-1 ctx median=51,865 p90=65,659 | 251+ call sessions=44 (60.9% of cache_read) | subagents=49.3%
    Top models: claude-opus-5-5=17.87B, claude-fable-5-2=2.49B, claude-sonnet-5-5=1.82B
- Codex CLI: total=10,253,674,644 (10.25B) | cache_read=10,016,093,056 (10.02B) (97.7%) | out=34,108,697 (34.1M) | sessions=1,405 calls=73,046
    Sources: vscode:33 (5.19B), exec:1193 (2.90B), subagent:42 (63.5M+)
- Antigravity (agy): total=3,583,919,351 (3.58B) | cache_read=3,342,223,248 (3.34B) (93.3%) | out=63,769,847 (63.8M) | sessions=1,381 calls=16,798

$ context-hygiene xray --days 30
=== Turn-1 Payload X-Ray (since 2026-11-01) ===
Claude Global Skills : 59 active (~11,381 tok) -> 32 zero-call candidates (~6,502 tok/turn)
Claude Global Agents : 34 active (~2,849 tok)  -> 32 zero-call candidates (~2,713 tok/turn)
Claude Plugins:
  - [ON ] vercel-plugin@vercel-vercel-plugin: skills=35 agents=3 fm~28,915 tok | used: skill=5 mcp=175
  - [ON ] gws@gws-marketplace: skills=5 agents=1 fm~755 tok | used: skill=0 mcp=0
Latest Main Session Turn-1: 98,259 tok | deferred_tools=412 {'vercel-plugin': 284, 'TinyFish': 38, 'builtin': 25, 'claude-in-chrome': 20, ...}
Largest MEMORY.md: my-media-project(~7,108t), my-notes-app(~6,664t), my-web-app(~5,912t)
Other global skills: Codex=56 (incl. remote plugins), Antigravity(agy)=14
Detected Next/Vercel projects (for local plugin scoping): 29
```

Notice how `xray` splits Turn-1 bloat into **static schema/plugin overhead** (284 unused plugin tools, 32 zero-call skills/agents) vs **project memory (`MEMORY.md`)**, so you know immediately what can be disabled globally without touching active project context.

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
| Turn-1 payload X-ray (0-call vs active) | No | No | **Yes** |
| Safe archive + external symlink protection | No | No | **Yes** |
| Non-blocking boundary hook (0 context cost) | No | No | **Yes** |
| Adds Turn-1 overhead itself | None | High | **~63 tok wrapper** |
| 1-command byte-for-byte rollback | N/A | N/A | **Yes** |

---

## Quickstart

### 10-Second Read-Only Trial (No Install)
```bash
# With uv (recommended)
uvx --from git+https://github.com/epoko77-ai/context-hygiene.git context-hygiene xray --days 30

# Or with pipx
pipx run --spec git+https://github.com/epoko77-ai/context-hygiene.git context-hygiene xray --days 30
```

### Install Permanently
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

1. **Never deletes files**: Unused skills and agents are moved to `~/.claude/skills-archive/` and `~/.claude/agents-archive/` and logged in `~/.ai-rules/backups/<timestamp>/manifest.json`.
2. **External symlink protection**: Any skill targeted by a symlink in `~/.gemini/skills`, `~/.agents/skills`, or `~/.codex/skills` is automatically protected from archiving.
3. **Non-blocking hooks**: Always exits `0` and writes advisories strictly to `stderr`.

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
