"""Multi-agent token and prompt-cache audit across Claude Code, Codex CLI, and Antigravity."""

from __future__ import annotations

import datetime
import json
import os
import sqlite3
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .utils import format_num, parse_iso_timestamp


def audit_claude(home: Path, cutoff: datetime.datetime) -> Dict[str, Any]:
    """Aggregate Claude Code token usage with (message.id, requestId) deduplication."""
    projects_dir = home / ".claude" / "projects"
    if not projects_dir.exists():
        return {"available": False, "reason": "not_found"}

    cutoff_ts = cutoff.timestamp()
    by_model: Dict[str, List[int]] = defaultdict(lambda: [0, 0, 0, 0, 0])  # inp, cc, cr, out, calls
    subagent_cache_read = 0
    long_sessions_count = 0
    long_sessions_cache_read = 0
    turn1_sizes: List[int] = []
    sessions_count = 0
    total_calls = 0

    for root, _, files in os.walk(projects_dir):
        for fn in files:
            if not fn.endswith(".jsonl"):
                continue
            fpath = Path(root) / fn
            try:
                if fpath.stat().st_mtime < cutoff_ts - 86400:
                    continue
            except OSError:
                continue

            seen: Dict[Tuple[str, ...], Tuple[datetime.datetime, str, int, int, int, int]] = {}
            try:
                with fpath.open("r", encoding="utf-8", errors="replace") as fp:
                    for line_no, line in enumerate(fp):
                        if '"usage"' not in line:
                            continue
                        try:
                            obj = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        if not isinstance(obj, dict):
                            continue
                        msg = obj.get("message")
                        if not isinstance(msg, dict) or not isinstance(msg.get("usage"), dict):
                            continue
                        model = msg.get("model") or "unknown"
                        if model == "<synthetic>":
                            continue
                        dt = parse_iso_timestamp(obj.get("timestamp"))
                        if dt is None or dt < cutoff:
                            continue
                        u = msg["usage"]
                        inp = int(u.get("input_tokens") or 0)
                        cc = int(u.get("cache_creation_input_tokens") or 0)
                        cr = int(u.get("cache_read_input_tokens") or 0)
                        out = int(u.get("output_tokens") or 0)
                        if inp == 0 and cc == 0 and cr == 0 and out == 0:
                            continue
                        mid = msg.get("id")
                        rid = obj.get("requestId")
                        key = (str(mid or ""), str(rid or "")) if (mid or rid) else ("__noid__", str(fpath), str(line_no))
                        rec = (dt, str(model), inp, cc, cr, out)
                        prev = seen.get(key)
                        if prev is None or (out, dt) >= (prev[5], prev[0]):
                            seen[key] = rec
            except OSError:
                continue

            if not seen:
                continue

            sessions_count += 1
            ordered = sorted(seen.values(), key=lambda r: r[0])
            is_sub = "/subagents/" in str(fpath).replace("\\", "/")
            sess_cr = 0
            for idx, (_, model, inp, cc, cr, out) in enumerate(ordered):
                m = by_model[model]
                m[0] += inp
                m[1] += cc
                m[2] += cr
                m[3] += out
                m[4] += 1
                sess_cr += cr
                total_calls += 1
                if idx == 0 and not is_sub:
                    ctx = inp + cc + cr
                    if ctx > 0:
                        turn1_sizes.append(ctx)

            if is_sub:
                subagent_cache_read += sess_cr
            if len(ordered) >= 251:
                long_sessions_count += 1
                long_sessions_cache_read += sess_cr

    tot_in = sum(v[0] for v in by_model.values())
    tot_cc = sum(v[1] for v in by_model.values())
    tot_cr = sum(v[2] for v in by_model.values())
    tot_out = sum(v[3] for v in by_model.values())
    tot_all = tot_in + tot_cc + tot_cr + tot_out

    turn1_sizes.sort()
    t1_med = turn1_sizes[len(turn1_sizes) // 2] if turn1_sizes else 0
    t1_p90 = turn1_sizes[int(len(turn1_sizes) * 0.9)] if turn1_sizes else 0

    models_out = {
        m: {
            "total": v[0] + v[1] + v[2] + v[3],
            "input_uncached": v[0],
            "cache_create": v[1],
            "cache_read": v[2],
            "output": v[3],
            "calls": v[4],
        }
        for m, v in sorted(by_model.items(), key=lambda x: -(x[1][0] + x[1][1] + x[1][2] + x[1][3]))
    }

    return {
        "available": True,
        "sessions": sessions_count,
        "calls": total_calls,
        "total_tokens": tot_all,
        "input_uncached": tot_in,
        "cache_create": tot_cc,
        "cache_read": tot_cr,
        "output": tot_out,
        "cache_read_pct": round((tot_cr / tot_all * 100), 1) if tot_all else 0.0,
        "subagent_cache_read": subagent_cache_read,
        "subagent_cache_read_pct": round((subagent_cache_read / tot_cr * 100), 1) if tot_cr else 0.0,
        "long_sessions_251plus": long_sessions_count,
        "long_sessions_cache_read": long_sessions_cache_read,
        "long_sessions_cache_read_pct": round((long_sessions_cache_read / tot_cr * 100), 1) if tot_cr else 0.0,
        "turn1_median": t1_med,
        "turn1_p90": t1_p90,
        "by_model": models_out,
    }


def audit_codex(home: Path, cutoff: datetime.datetime) -> Dict[str, Any]:
    """Aggregate Codex CLI/VS Code token usage from rollout JSONL deltas."""
    sessions_dir = home / ".codex" / "sessions"
    if not sessions_dir.exists():
        return {"available": False, "reason": "not_found"}

    cutoff_ts = cutoff.timestamp()
    by_model: Dict[str, List[int]] = defaultdict(lambda: [0, 0, 0, 0, 0, 0])  # in_tot, cached, out, reas, total, evts
    sessions_count = 0
    total_calls = 0

    for root, _, files in os.walk(sessions_dir):
        for fn in files:
            if not fn.endswith(".jsonl"):
                continue
            fpath = Path(root) / fn
            try:
                if fpath.stat().st_mtime < cutoff_ts - 86400:
                    continue
            except OSError:
                continue

            prev_tot: Optional[Tuple[int, int, int, int, int]] = None
            cur_model: Optional[str] = None
            file_had_in_range = False

            try:
                with fpath.open("r", encoding="utf-8", errors="replace") as fp:
                    for line in fp:
                        if '"turn_context"' not in line and '"token_count"' not in line and '"session_meta"' not in line:
                            continue
                        try:
                            obj = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        if not isinstance(obj, dict):
                            continue
                        t = obj.get("type")
                        payload = obj.get("payload")
                        if not isinstance(payload, dict):
                            continue
                        if t == "turn_context" and payload.get("model"):
                            cur_model = str(payload["model"])
                        elif t == "session_meta" and payload.get("model") and not cur_model:
                            cur_model = str(payload["model"])
                        elif t == "event_msg" and payload.get("type") == "token_count":
                            info = payload.get("info")
                            if not isinstance(info, dict):
                                continue
                            tu = info.get("total_token_usage")
                            if not isinstance(tu, dict):
                                continue
                            cur_in = int(tu.get("input_tokens") or 0)
                            cur_cached = int(tu.get("cached_input_tokens") or 0)
                            cur_out = int(tu.get("output_tokens") or 0)
                            cur_reas = int(tu.get("reasoning_output_tokens") or 0)
                            cur_tot = int(tu.get("total_tokens") or (cur_in + cur_out))
                            cur_tuple = (cur_in, cur_cached, cur_out, cur_reas, cur_tot)

                            if prev_tot is None or cur_tot < prev_tot[4]:
                                d_in, d_cached, d_out, d_reas, d_tot = cur_tuple
                            else:
                                d_in = cur_in - prev_tot[0]
                                d_cached = cur_cached - prev_tot[1]
                                d_out = cur_out - prev_tot[2]
                                d_reas = cur_reas - prev_tot[3]
                                d_tot = cur_tot - prev_tot[4]
                            prev_tot = cur_tuple

                            if d_tot <= 0 and d_in <= 0 and d_out <= 0:
                                continue

                            dt = parse_iso_timestamp(obj.get("timestamp"))
                            if dt is None or dt < cutoff:
                                continue

                            file_had_in_range = True
                            total_calls += 1
                            m = by_model[cur_model or "unknown"]
                            m[0] += d_in
                            m[1] += d_cached
                            m[2] += d_out
                            m[3] += d_reas
                            m[4] += d_tot
                            m[5] += 1
            except OSError:
                continue

            if file_had_in_range:
                sessions_count += 1

    # Optional source summary from state_5.sqlite
    sources: Dict[str, Dict[str, int]] = {}
    db_path = home / ".codex" / "state_5.sqlite"
    if db_path.exists():
        try:
            conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
            rows = conn.execute(
                "SELECT source, COUNT(*), COALESCE(SUM(tokens_used), 0) FROM threads WHERE created_at >= ? GROUP BY source ORDER BY SUM(tokens_used) DESC LIMIT 6",
                (int(cutoff_ts),),
            ).fetchall()
            for src, cnt, tok in rows:
                label = "subagent" if str(src).startswith("{") else str(src)
                entry = sources.setdefault(label, {"threads": 0, "tokens": 0})
                entry["threads"] += int(cnt)
                entry["tokens"] += int(tok)
            conn.close()
        except sqlite3.Error:
            pass

    tot_in_all = sum(v[0] for v in by_model.values())
    tot_cached = sum(v[1] for v in by_model.values())
    tot_out = sum(v[2] for v in by_model.values())
    tot_reas = sum(v[3] for v in by_model.values())
    tot_all = sum(v[4] for v in by_model.values())
    tot_uncached = max(0, tot_in_all - tot_cached)

    models_out = {
        m: {
            "total": v[4],
            "input_uncached": max(0, v[0] - v[1]),
            "cache_read": v[1],
            "output": v[2],
            "reasoning_output": v[3],
            "calls": v[5],
        }
        for m, v in sorted(by_model.items(), key=lambda x: -x[1][4])
    }

    return {
        "available": True,
        "sessions": sessions_count,
        "calls": total_calls,
        "total_tokens": tot_all,
        "input_uncached": tot_uncached,
        "cache_create": 0,
        "cache_read": tot_cached,
        "output": tot_out,
        "reasoning_output": tot_reas,
        "cache_read_pct": round((tot_cached / tot_all * 100), 1) if tot_all else 0.0,
        "by_model": models_out,
        "sources": sources,
    }


def audit_agy(home: Path, cutoff: datetime.datetime) -> Dict[str, Any]:
    """Aggregate Antigravity CLI (agy) token usage from brain transcript logs."""
    brain_dir = home / ".gemini" / "antigravity-cli" / "brain"
    try:
        exists = brain_dir.exists()
    except PermissionError as exc:
        return {"available": False, "permission_denied": True, "reason": str(exc)}
    if not exists:
        return {"available": False, "reason": "not_found"}

    cutoff_ts = cutoff.timestamp()
    by_model: Dict[str, List[int]] = defaultdict(lambda: [0, 0, 0, 0, 0])  # inp, cr, cc, out, calls
    sessions_count = 0
    total_calls = 0

    try:
        conv_dirs = [p for p in brain_dir.iterdir() if p.is_dir()]
    except PermissionError as exc:
        return {"available": False, "permission_denied": True, "reason": str(exc)}

    for cdir in conv_dirs:
        logs_dir = cdir / ".system_generated" / "logs"
        tpath = logs_dir / "transcript.jsonl"
        if not tpath.exists():
            alt = logs_dir / "transcript_full.jsonl"
            if alt.exists():
                tpath = alt
            else:
                continue
        try:
            if tpath.stat().st_mtime < cutoff_ts - 86400:
                continue
        except OSError:
            continue

        conv_had = False
        try:
            with tpath.open("r", encoding="utf-8", errors="replace") as fp:
                for line in fp:
                    if "tokens" not in line:
                        continue
                    try:
                        obj = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if not isinstance(obj, dict):
                        continue
                    if not any(k in obj for k in ("input_tokens", "cache_read_tokens", "output_tokens")):
                        continue
                    dt = parse_iso_timestamp(obj.get("created_at"))
                    if dt is None or dt < cutoff:
                        continue
                    inp = int(obj.get("input_tokens") or 0)
                    cr = int(obj.get("cache_read_tokens") or 0)
                    cc = int(obj.get("cache_creation_tokens") or obj.get("cache_write_tokens") or 0)
                    out = int(obj.get("output_tokens") or 0)
                    if inp == 0 and cr == 0 and cc == 0 and out == 0:
                        continue
                    conv_had = True
                    total_calls += 1
                    model = str(obj.get("model") or ("checkpoint" if obj.get("type") == "CHECKPOINT" else "unknown"))
                    m = by_model[model]
                    m[0] += inp
                    m[1] += cr
                    m[2] += cc
                    m[3] += out
                    m[4] += 1
        except OSError:
            continue

        if conv_had:
            sessions_count += 1

    tot_in = sum(v[0] for v in by_model.values())
    tot_cr = sum(v[1] for v in by_model.values())
    tot_cc = sum(v[2] for v in by_model.values())
    tot_out = sum(v[3] for v in by_model.values())
    tot_all = tot_in + tot_cr + tot_cc + tot_out

    models_out = {
        m: {
            "total": v[0] + v[1] + v[2] + v[3],
            "input_uncached": v[0],
            "cache_create": v[2],
            "cache_read": v[1],
            "output": v[3],
            "calls": v[4],
        }
        for m, v in sorted(by_model.items(), key=lambda x: -(x[1][0] + x[1][1] + x[1][2] + x[1][3]))
    }

    return {
        "available": True,
        "sessions": sessions_count,
        "calls": total_calls,
        "total_tokens": tot_all,
        "input_uncached": tot_in,
        "cache_create": tot_cc,
        "cache_read": tot_cr,
        "output": tot_out,
        "cache_read_pct": round((tot_cr / tot_all * 100), 1) if tot_all else 0.0,
        "by_model": models_out,
    }


def run_audit(home: Path, cutoff: datetime.datetime) -> Dict[str, Any]:
    """Run token & cache audit across Claude Code, Codex CLI, and Antigravity."""
    tools = {
        "claude_code": audit_claude(home, cutoff),
        "codex": audit_codex(home, cutoff),
        "antigravity": audit_agy(home, cutoff),
    }
    avail = [v for v in tools.values() if v.get("available")]
    grand_total = sum(v["total_tokens"] for v in avail)
    grand_cr = sum(v["cache_read"] for v in avail)
    grand_out = sum(v["output"] for v in avail)
    grand_in = sum(v["input_uncached"] for v in avail)
    grand_cc = sum(v["cache_create"] for v in avail)
    return {
        "since": cutoff.isoformat(),
        "home": str(home),
        "grand_total": grand_total,
        "grand_input_uncached": grand_in,
        "grand_cache_create": grand_cc,
        "grand_cache_read": grand_cr,
        "grand_output": grand_out,
        "grand_cache_read_pct": round((grand_cr / grand_total * 100), 1) if grand_total else 0.0,
        "tools": tools,
    }


def format_audit_report(data: Dict[str, Any]) -> str:
    """Format audit result dictionary into a human-readable CLI report."""
    lines = [
        f"=== Context Hygiene Audit (since {data['since'][:10]}) ===",
        f"Grand Total: {format_num(data['grand_total'])} | Cache Read: {format_num(data['grand_cache_read'])} ({data['grand_cache_read_pct']}%) | Output: {format_num(data['grand_output'])}",
        "",
    ]
    labels = [("claude_code", "Claude Code"), ("codex", "Codex CLI"), ("antigravity", "Antigravity (agy)")]
    for key, label in labels:
        t = data["tools"][key]
        if not t.get("available"):
            note = "permission denied (run outside sandbox)" if t.get("permission_denied") else t.get("reason", "unavailable")
            lines.append(f"- {label}: unavailable ({note})")
            continue
        lines.append(
            f"- {label}: total={format_num(t['total_tokens'])} | cache_read={format_num(t['cache_read'])} ({t['cache_read_pct']}%) | out={format_num(t['output'])} | sessions={t['sessions']:,} calls={t['calls']:,}"
        )
        if key == "claude_code":
            lines.append(
                f"    Turn-1 ctx median={t['turn1_median']:,} p90={t['turn1_p90']:,} | 251+ call sessions={t['long_sessions_251plus']} ({t['long_sessions_cache_read_pct']}% of cache_read) | subagents={t['subagent_cache_read_pct']}%"
            )
        elif key == "codex" and t.get("sources"):
            src_str = ", ".join(f"{k}:{v['threads']} ({format_num(v['tokens'])})" for k, v in list(t["sources"].items())[:4])
            lines.append(f"    Sources: {src_str}")
        top_models = list(t.get("by_model", {}).items())[:3]
        if top_models:
            m_str = ", ".join(f"{m}={format_num(v['total'])}" for m, v in top_models)
            lines.append(f"    Top models: {m_str}")
    return "\n".join(lines)
