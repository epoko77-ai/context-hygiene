"""Shared utility helpers for context-hygiene (Python stdlib only)."""

from __future__ import annotations

import datetime
import os
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple


def resolve_home(home_override: Optional[str] = None) -> Path:
    """Resolve user home directory from explicit override, env var, or Path.home()."""
    if home_override:
        return Path(home_override).expanduser().resolve()
    env_home = os.environ.get("CONTEXT_HYGIENE_HOME")
    if env_home:
        return Path(env_home).expanduser().resolve()
    return Path.home()


def est_tokens(text: str) -> int:
    """Estimate token count using weighted ASCII (~3.8 chars/tok) and CJK (~1.4 chars/tok)."""
    if not text:
        return 0
    cjk = sum(1 for ch in text if ord(ch) > 0x2E80)
    ascii_chars = len(text) - cjk
    return int(ascii_chars / 3.8 + cjk / 1.4)


def parse_frontmatter(path: Path) -> Tuple[str, str, int]:
    """Return (name, frontmatter_body, full_char_len) for a markdown file."""
    try:
        txt = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return path.parent.name, "", 0
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n", txt, re.DOTALL)
    fm = m.group(1) if m else ""
    name_m = re.search(r"^name:\s*(.+)$", fm, re.MULTILINE)
    if name_m:
        name = name_m.group(1).strip().strip("\"'")
    else:
        name = path.parent.name if path.name == "SKILL.md" else path.stem
    return name, fm, len(txt)


def parse_since(since: Optional[str] = None, days: Optional[int] = None) -> datetime.datetime:
    """Parse --since YYYY-MM-DD or --days N into a local-timezone-aware cutoff datetime."""
    local_tz = datetime.datetime.now().astimezone().tzinfo or datetime.timezone.utc
    if since:
        dt = datetime.datetime.strptime(since.strip(), "%Y-%m-%d")
        return dt.replace(tzinfo=local_tz)
    n_days = 30 if days is None else max(1, int(days))
    now_local = datetime.datetime.now(local_tz)
    start_of_today = now_local.replace(hour=0, minute=0, second=0, microsecond=0)
    return start_of_today - datetime.timedelta(days=n_days - 1)


def parse_iso_timestamp(ts_str: Optional[str]) -> Optional[datetime.datetime]:
    """Parse an ISO-8601 timestamp string (supporting trailing Z) into aware datetime."""
    if not ts_str or not isinstance(ts_str, str):
        return None
    try:
        dt = datetime.datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=datetime.timezone.utc)
        return dt
    except ValueError:
        return None


def collect_external_symlink_targets(home: Path) -> Dict[str, List[str]]:
    """Map realpath -> symlink paths for skills referenced from Gemini/Agents/Codex dirs."""
    refs: Dict[str, List[str]] = {}
    watch_dirs = [
        home / ".gemini" / "skills",
        home / ".agents" / "skills",
        home / ".codex" / "skills",
    ]
    for base in watch_dirs:
        if not base.exists():
            continue
        try:
            entries = list(base.iterdir())
        except OSError:
            continue
        for entry in entries:
            if entry.is_symlink():
                real = os.path.realpath(entry)
                refs.setdefault(real, []).append(str(entry))
    return refs


def find_broken_symlinks(home: Path) -> List[Tuple[str, str]]:
    """Find broken symlinks across Claude, Gemini, Agents, and Codex skill directories."""
    broken: List[Tuple[str, str]] = []
    watch_dirs = [
        home / ".gemini" / "skills",
        home / ".agents" / "skills",
        home / ".codex" / "skills",
        home / ".claude" / "skills",
    ]
    for base in watch_dirs:
        if not base.exists():
            continue
        try:
            entries = sorted(base.iterdir())
        except OSError:
            continue
        for entry in entries:
            if entry.is_symlink() and not entry.exists():
                try:
                    target = os.readlink(entry)
                except OSError:
                    target = "<unreadable>"
                broken.append((str(entry), target))
    return broken


def format_num(n: int) -> str:
    """Format an integer with comma separators and compact M/B suffix when large."""
    if n >= 1_000_000_000:
        return f"{n:,} ({n / 1_000_000_000:.2f}B)"
    if n >= 1_000_000:
        return f"{n:,} ({n / 1_000_000:.1f}M)"
    return f"{n:,}"
