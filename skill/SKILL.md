---
name: context-hygiene
description: Audit Turn-1 context bloat and prompt cache reads across Claude Code, Codex, and Antigravity, safely archive unused globals, and install non-blocking boundary guards with 1-command rollback.
version: 0.1.0
---

# context-hygiene

Zero-LLM CLI + non-blocking hook that reduces prompt cache reads without model downgrades or lossy auto-compaction.

## Workflow

1. **Audit & X-ray (read-only)**:
   ```bash
   context-hygiene audit --days 30
   context-hygiene xray --days 30
   ```
   If `context-hygiene` is not on `PATH`, run `python3 -m context_hygiene ...` from the repo.

2. **Preview before any mutation**:
   ```bash
   context-hygiene apply --dry-run
   ```
   Show the user: Turn-1 bloat sources, zero-call skills/agents eligible for archiving (externally symlinked skills are always protected), and session-boundary hook/rule changes.

3. **Apply only after confirmation**:
   ```bash
   context-hygiene apply --lang en   # or --lang ko
   ```

4. **Rollback or restore anytime**:
   ```bash
   context-hygiene rollback latest
   context-hygiene restore --skill <name>
   context-hygiene status
   ```
