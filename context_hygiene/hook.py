"""Non-blocking runtime context-hygiene hook for Claude Code (stderr-only, exit 0)."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

RISKY_BASH_PATTERNS = [
    r"\bnpm\s+(test|run\s+build|install)\b",
    r"\bpytest\b",
    r"\bgo\s+test\b",
    r"\bcargo\s+(test|build)\b",
    r"\bnext\s+build\b",
    r"\bcat\s+\S+\.(log|txt|json)\b",
    r"\bjournalctl\b",
    r"\bdocker\s+logs\b",
]

FILTER_PATTERNS = [
    r"\|\s*(grep|rg|head|tail|awk|sed|wc|cut|sort|uniq)",
    r"\d+>\s*\S+",
    r">\s*\S+\.log",
    r"2>/dev/null",
]


def _warn(msg: str) -> None:
    print(msg, file=sys.stderr)


def _get_lang(lang_override: Optional[str] = None) -> str:
    val = (lang_override or os.environ.get("CONTEXT_HYGIENE_LANG") or "en").strip().lower()
    return "ko" if val.startswith("ko") else "en"


def _session_key(payload: Dict[str, Any]) -> str:
    sid = payload.get("session_id")
    if isinstance(sid, str) and sid.strip():
        raw = sid.strip()
    else:
        raw = os.environ.get("CLAUDE_SESSION_ID") or f"pid{os.getppid()}"
    return re.sub(r"[^a-zA-Z0-9_-]", "_", raw)[:48]


def _state_file(session_key: str, suffix: str) -> Path:
    return Path(tempfile.gettempdir()) / f"ctxhygiene_{session_key}_{suffix}"


def _bump_calls(session_key: str, increment: bool) -> int:
    p = _state_file(session_key, "calls")
    count = 0
    if p.exists():
        try:
            count = int(p.read_text(encoding="utf-8").strip() or "0")
        except (OSError, ValueError):
            count = 0
    if increment:
        count += 1
        try:
            p.write_text(str(count), encoding="utf-8")
        except OSError:
            pass
    return count


def _read_statusline_metrics(home: Path, payload_sid: Optional[str]) -> Tuple[int, int]:
    """Read (requests, ctx_tokens) from ~/.claude/statusline-last.json when fresh and matching."""
    sl_path = home / ".claude" / "statusline-last.json"
    if not sl_path.exists():
        return 0, 0
    try:
        if time.time() - sl_path.stat().st_mtime > 1800:
            return 0, 0
        data = json.loads(sl_path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return 0, 0
        if payload_sid and data.get("session_id") and data.get("session_id") != payload_sid:
            return 0, 0
        if not payload_sid:
            return 0, 0
        pc = data.get("prompt_cache") or {}
        reqs = int(pc.get("requests") or 0) if isinstance(pc, dict) else 0
        cw = data.get("context_window") or {}
        ctx = 0
        if isinstance(cw, dict):
            cu = cw.get("current_usage") or {}
            if isinstance(cu, dict):
                ctx = (
                    int(cu.get("input_tokens") or 0)
                    + int(cu.get("cache_creation_input_tokens") or 0)
                    + int(cu.get("cache_read_input_tokens") or 0)
                )
            if ctx == 0:
                ctx = int(cw.get("total_input_tokens") or 0)
        return reqs, ctx
    except Exception:
        return 0, 0


def _read_transcript_tail_ctx(payload: Dict[str, Any]) -> int:
    """Fallback when statusline-last.json is absent: read latest message.usage from last 64KB."""
    tp = payload.get("transcript_path")
    if not isinstance(tp, str) or not tp:
        return 0
    p = Path(tp)
    if not p.exists():
        return 0
    try:
        size = p.stat().st_size
        with p.open("rb") as fp:
            if size > 65536:
                fp.seek(-65536, os.SEEK_END)
            tail = fp.read().decode("utf-8", errors="replace")
        for line in reversed(tail.splitlines()):
            if '"usage"' not in line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            msg = obj.get("message")
            if isinstance(msg, dict) and isinstance(msg.get("usage"), dict):
                u = msg["usage"]
                if msg.get("model") == "<synthetic>":
                    continue
                return (
                    int(u.get("input_tokens") or 0)
                    + int(u.get("cache_creation_input_tokens") or 0)
                    + int(u.get("cache_read_input_tokens") or 0)
                )
        return 0
    except OSError:
        return 0


def check_session_boundary(
    payload: Dict[str, Any],
    *,
    home: Optional[Path] = None,
    increment_call: bool = False,
    lang: Optional[str] = None,
) -> bool:
    """H9-01: Emit a single non-blocking stderr advisory once session crosses call/context threshold."""
    skey = _session_key(payload)
    warned_marker = _state_file(skey, "warned_long")
    if warned_marker.exists():
        return False

    warn_calls = int(os.environ.get("CONTEXT_HYGIENE_WARN_CALLS", "150"))
    warn_ctx = int(os.environ.get("CONTEXT_HYGIENE_WARN_CTX", "350000"))

    calls = _bump_calls(skey, increment_call)
    resolved_home = home or Path.home()
    payload_sid = payload.get("session_id") if isinstance(payload.get("session_id"), str) else None
    sl_calls, ctx = _read_statusline_metrics(resolved_home, payload_sid)
    if sl_calls > calls:
        calls = sl_calls
    if ctx == 0:
        ctx = _read_transcript_tail_ctx(payload)

    if isinstance(payload.get("_test_calls"), int):
        calls = max(calls, payload["_test_calls"])
    if isinstance(payload.get("_test_ctx"), int):
        ctx = max(ctx, payload["_test_ctx"])

    if calls >= warn_calls or ctx >= warn_ctx:
        if _get_lang(lang) == "ko":
            _warn(
                f"[context-hygiene H9-01] 장기 세션 감지 (호출 {calls}회 / 컨텍스트 {ctx:,} tok) — "
                "진행 중인 작업은 그대로 마치되, 다음 작업 경계에서 짧은 인계 노트 후 /clear(새 세션) 권장. (차단 아님)"
            )
        else:
            _warn(
                f"[context-hygiene H9-01] Long session detected (calls={calls}, ctx={ctx:,} tok) — "
                "finish your current task, then consider a short handoff note + /clear at the next natural boundary. (non-blocking)"
            )
        try:
            warned_marker.write_text("1", encoding="utf-8")
        except OSError:
            pass
        return True
    return False


def check_pretooluse(payload: Dict[str, Any], *, lang: Optional[str] = None) -> bool:
    """Warn non-blockingly on unfiltered high-stdout commands or duplicate whole-file reads."""
    tool_name = str(payload.get("tool_name") or (payload.get("tool") or {}).get("name") or "").strip()
    tool_input = payload.get("tool_input") or payload.get("input") or {}
    if not isinstance(tool_input, dict):
        return False
    is_ko = _get_lang(lang) == "ko"

    if tool_name == "Bash":
        cmd = str(tool_input.get("command") or "").strip()
        if len(cmd) < 5:
            return False
        if any(re.search(p, cmd, re.IGNORECASE) for p in RISKY_BASH_PATTERNS):
            if not any(re.search(p, cmd, re.IGNORECASE) for p in FILTER_PATTERNS):
                if is_ko:
                    _warn(f"[context-hygiene H2-02] 대용량 stdout 위험 명령: `{cmd[:70]}` -> `/tmp/out.log` 저장 또는 에러 필터 권장. (차단 아님)")
                else:
                    _warn(f"[context-hygiene H2-02] High-stdout command: `{cmd[:70]}` -> consider redirecting to `/tmp/out.log` or filtering errors. (non-blocking)")
                return True
    elif tool_name == "Read":
        fpath = str(tool_input.get("file_path") or "").strip()
        if not fpath or tool_input.get("offset") is not None or tool_input.get("limit") is not None:
            return False
        skey = _session_key(payload)
        reads_file = _state_file(skey, "reads")
        try:
            seen = set(reads_file.read_text(encoding="utf-8").splitlines()) if reads_file.exists() else set()
        except OSError:
            seen = set()
        if fpath in seen:
            if is_ko:
                _warn(f"[context-hygiene H2-01] 전체 파일 재읽기 감지: {fpath} -> 필요한 라인 범위(offset/limit)만 읽기를 권장. (차단 아님)")
            else:
                _warn(f"[context-hygiene H2-01] Repeated full-file Read: {fpath} -> consider reading only needed line ranges (offset/limit). (non-blocking)")
            return True
        seen.add(fpath)
        try:
            reads_file.write_text("\n".join(sorted(seen)), encoding="utf-8")
        except OSError:
            pass
    return False


def run_hook_event(mode: str, payload: Dict[str, Any], *, home: Optional[Path] = None, lang: Optional[str] = None) -> int:
    """Dispatch hook event safely; always returns 0."""
    try:
        if mode == "userprompt":
            check_session_boundary(payload, home=home, increment_call=False, lang=lang)
        elif mode == "pretooluse":
            check_pretooluse(payload, lang=lang)
        elif mode == "posttooluse":
            check_session_boundary(payload, home=home, increment_call=True, lang=lang)
    except Exception:
        pass
    return 0


def self_test(lang: Optional[str] = None) -> int:
    """Run deterministic self-tests in an isolated temp session."""
    sid = f"selftest_{os.getpid()}_{int(time.time())}"
    skey = _session_key({"session_id": sid})
    for suf in ("calls", "warned_long", "reads"):
        p = _state_file(skey, suf)
        if p.exists():
            p.unlink()

    _warn("=== [context-hygiene hook self-test] ===")
    assert check_pretooluse({"session_id": sid, "tool_name": "Bash", "tool_input": {"command": "pytest"}}, lang=lang) is True
    assert check_pretooluse({"session_id": sid, "tool_name": "Bash", "tool_input": {"command": "pytest > /tmp/p.log"}}, lang=lang) is False
    assert check_pretooluse({"session_id": sid, "tool_name": "Read", "tool_input": {"file_path": "/a/b.py"}}, lang=lang) is False
    assert check_pretooluse({"session_id": sid, "tool_name": "Read", "tool_input": {"file_path": "/a/b.py"}}, lang=lang) is True

    # H9-01: fires once and silences duplicate call in same session
    with tempfile.TemporaryDirectory() as td:
        tp = Path(td) / "transcript.jsonl"
        tp.write_text(json.dumps({"message": {"model": "claude-opus", "usage": {"input_tokens": 10, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 360000}}}) + "\n", encoding="utf-8")
        fired_1 = check_session_boundary({"session_id": sid, "transcript_path": str(tp)}, home=Path(td), increment_call=True, lang=lang)
        fired_2 = check_session_boundary({"session_id": sid, "transcript_path": str(tp)}, home=Path(td), increment_call=True, lang=lang)
        assert fired_1 is True and fired_2 is False

    for suf in ("calls", "warned_long", "reads"):
        p = _state_file(skey, suf)
        if p.exists():
            p.unlink()

    _warn("=== self-test passed (exit 0) ===")
    return 0


def main_hook(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="context-hygiene non-blocking hook")
    ap.add_argument("mode", choices=["userprompt", "pretooluse", "posttooluse", "self-test"])
    ap.add_argument("--lang", choices=["en", "ko"], default=None)
    args = ap.parse_args(argv)
    if args.mode == "self-test":
        return self_test(lang=args.lang)
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
        if not isinstance(payload, dict):
            payload = {}
    except Exception:
        payload = {}
    return run_hook_event(args.mode, payload, lang=args.lang)
