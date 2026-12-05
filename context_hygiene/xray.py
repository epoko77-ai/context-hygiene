"""Turn-1 payload X-ray and unused global skill/agent/plugin detector."""

from __future__ import annotations

import datetime
import glob
import json
import os
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from .utils import collect_external_symlink_targets, est_tokens, parse_frontmatter, parse_iso_timestamp

DEFAULT_KEEP_SKILLS: Set[str] = {
    "context-hygiene",
    "skill-creator",
    "tokenhabit",
    "tokensave",
}


def _scan_claude_usage(home: Path, cutoff: datetime.datetime) -> Dict[str, Any]:
    projects_dir = home / ".claude" / "projects"
    skill_calls: Counter = Counter()
    agent_calls: Counter = Counter()
    tool_calls: Counter = Counter()
    latest_main_file: Optional[Path] = None
    latest_mtime = -1.0

    if not projects_dir.exists():
        return {
            "skill_calls": skill_calls,
            "agent_calls": agent_calls,
            "tool_calls": tool_calls,
            "latest_main_file": None,
        }

    cutoff_ts = cutoff.timestamp()
    for root, _, files in os.walk(projects_dir):
        for fn in files:
            if not fn.endswith(".jsonl"):
                continue
            fpath = Path(root) / fn
            try:
                mt = fpath.stat().st_mtime
            except OSError:
                continue
            rel = str(fpath.relative_to(projects_dir)).replace("\\", "/")
            if "/subagents/" not in rel and mt > latest_mtime:
                latest_mtime = mt
                latest_main_file = fpath
            if mt < cutoff_ts - 86400:
                continue
            try:
                with fpath.open("r", encoding="utf-8", errors="replace") as fp:
                    for line in fp:
                        if '"tool_use"' not in line:
                            continue
                        try:
                            obj = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        dt = parse_iso_timestamp(obj.get("timestamp"))
                        if dt is None or dt < cutoff:
                            continue
                        msg = obj.get("message")
                        if not isinstance(msg, dict):
                            continue
                        content = msg.get("content")
                        if not isinstance(content, list):
                            continue
                        for blk in content:
                            if not isinstance(blk, dict) or blk.get("type") != "tool_use":
                                continue
                            tn = str(blk.get("name") or "")
                            tool_calls[tn] += 1
                            inp = blk.get("input") or {}
                            if tn == "Skill" and isinstance(inp, dict):
                                sk = str(inp.get("skill") or "")
                                if sk:
                                    skill_calls[sk] += 1
                            elif tn in ("Agent", "Task") and isinstance(inp, dict):
                                st = str(inp.get("subagent_type") or "general")
                                agent_calls[st] += 1
            except OSError:
                continue

    return {
        "skill_calls": skill_calls,
        "agent_calls": agent_calls,
        "tool_calls": tool_calls,
        "latest_main_file": latest_main_file,
    }


def _inspect_latest_turn1(fpath: Optional[Path]) -> Dict[str, Any]:
    if fpath is None or not fpath.exists():
        return {}
    result: Dict[str, Any] = {"file": str(fpath)}
    deferred_by_prefix: Counter = Counter()
    try:
        with fpath.open("r", encoding="utf-8", errors="replace") as fp:
            for idx, line in enumerate(fp):
                if idx > 80:
                    break
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                tp = obj.get("type")
                att = obj.get("attachment")
                if tp == "attachment" and isinstance(att, dict):
                    atp = att.get("type")
                    if atp == "deferred_tools_delta":
                        names = att.get("addedNames") or []
                        for n in names:
                            s = str(n)
                            if s.startswith("mcp__") and "__" in s[5:]:
                                pref = s.split("__")[1]
                            elif s.startswith("plugin_"):
                                pref = s.split("__")[0]
                            else:
                                pref = "builtin"
                            deferred_by_prefix[pref] += 1
                        result["deferred_tools_total"] = len(names)
                        result["deferred_tools_by_prefix"] = dict(deferred_by_prefix.most_common(12))
                    elif atp == "agent_listing_delta":
                        result["agent_listing_count"] = len(att.get("addedTypes") or [])
                        result["agent_listing_tokens"] = est_tokens(line)
                    elif atp == "mcp_instructions_delta":
                        result["mcp_instruction_servers"] = list(att.get("addedNames") or [])
                        result["mcp_instruction_tokens"] = est_tokens(line)
                    elif atp == "skill_listing":
                        c = str(att.get("content") or "")
                        result["skill_listing_tokens"] = est_tokens(c)
                        result["skill_listing_count"] = sum(1 for x in c.splitlines() if x.startswith("- "))
                    elif atp == "instructions":
                        files = att.get("files") or []
                        result["instruction_files"] = [
                            {
                                "path": str(f.get("path") or ""),
                                "type": str(f.get("type") or ""),
                                "tokens": est_tokens(str(f.get("content") or "")),
                            }
                            for f in files
                            if isinstance(f, dict)
                        ]
                msg = obj.get("message")
                if isinstance(msg, dict) and isinstance(msg.get("usage"), dict) and msg.get("model") != "<synthetic>":
                    u = msg["usage"]
                    result["turn1_actual_tokens"] = (
                        int(u.get("input_tokens") or 0)
                        + int(u.get("cache_creation_input_tokens") or 0)
                        + int(u.get("cache_read_input_tokens") or 0)
                    )
                    break
    except OSError:
        return {}
    return result


def _inspect_plugins(home: Path, tool_calls: Counter, skill_calls: Counter) -> List[Dict[str, Any]]:
    settings_path = home / ".claude" / "settings.json"
    installed_path = home / ".claude" / "plugins" / "installed_plugins.json"
    enabled_map: Dict[str, bool] = {}
    if settings_path.exists():
        try:
            sdata = json.loads(settings_path.read_text(encoding="utf-8"))
            enabled_map = {k: bool(v) for k, v in (sdata.get("enabledPlugins") or {}).items()}
        except (OSError, json.JSONDecodeError):
            pass

    plugins_data: Dict[str, Any] = {}
    if installed_path.exists():
        try:
            idata = json.loads(installed_path.read_text(encoding="utf-8"))
            if isinstance(idata, dict) and isinstance(idata.get("plugins"), dict):
                plugins_data = idata["plugins"]
        except (OSError, json.JSONDecodeError):
            pass

    rows: List[Dict[str, Any]] = []
    all_ids = sorted(set(enabled_map.keys()) | set(plugins_data.keys()))
    for pid in all_ids:
        short = pid.split("@")[0]
        inst = plugins_data.get(pid)
        inst_obj = inst[0] if isinstance(inst, list) and inst else inst
        ipath = Path(inst_obj["installPath"]) if isinstance(inst_obj, dict) and inst_obj.get("installPath") else None
        pskills: List[Path] = []
        pagents: List[Path] = []
        if ipath and ipath.exists():
            pskills = [Path(p) for p in glob.glob(str(ipath / "**" / "SKILL.md"), recursive=True)]
            pagents = [Path(p) for p in glob.glob(str(ipath / "agents" / "*.md"))]
        fm_tok = sum(est_tokens(parse_frontmatter(p)[1]) for p in pskills + pagents)
        used_mcp = sum(v for k, v in tool_calls.items() if short in k.lower() and k.startswith("mcp__"))
        used_sk = sum(v for k, v in skill_calls.items() if k.startswith(f"{short}:"))
        rows.append(
            {
                "id": pid,
                "enabled": enabled_map.get(pid, False),
                "skills": len(pskills),
                "agents": len(pagents),
                "frontmatter_tokens": fm_tok,
                "mcp_calls": used_mcp,
                "skill_calls": used_sk,
            }
        )
    return rows


def _detect_vercel_projects(home: Path) -> List[str]:
    found: List[str] = []
    markers = ("vercel.json", "next.config.ts", "next.config.mjs", "next.config.js")
    try:
        entries = sorted(home.iterdir())
    except OSError:
        return found
    for d in entries:
        if not d.is_dir() or d.name.startswith("."):
            continue
        if any((d / m).exists() for m in markers):
            found.append(str(d))
    return found


def run_xray(home: Path, cutoff: datetime.datetime, keep_skills: Optional[Set[str]] = None) -> Dict[str, Any]:
    """Run static + empirical Turn-1 bloat X-ray and identify safe archive candidates."""
    keep_set = set(DEFAULT_KEEP_SKILLS)
    if keep_skills:
        keep_set.update(keep_skills)

    usage = _scan_claude_usage(home, cutoff)
    skill_calls: Counter = usage["skill_calls"]
    agent_calls: Counter = usage["agent_calls"]
    tool_calls: Counter = usage["tool_calls"]
    ext_refs = collect_external_symlink_targets(home)

    skills_dir = home / ".claude" / "skills"
    skill_rows: List[Dict[str, Any]] = []
    archive_skill_candidates: List[Dict[str, Any]] = []
    if skills_dir.exists():
        for entry in sorted(skills_dir.iterdir()):
            if entry.name.startswith("."):
                continue
            is_link = entry.is_symlink()
            broken_link = is_link and not entry.exists()
            real = os.path.realpath(entry)
            ext_ref_paths = ext_refs.get(real, [])
            sk_md = entry / "SKILL.md"
            fm_tok = 0
            skill_name = entry.name
            if not broken_link and sk_md.exists():
                skill_name, fm, _ = parse_frontmatter(sk_md)
                fm_tok = est_tokens(fm)

            calls = skill_calls.get(entry.name, 0) or skill_calls.get(skill_name, 0)
            protected = bool(ext_ref_paths) or entry.name in keep_set or entry.name == "synced"
            eligible = (broken_link or (calls == 0 and not protected and sk_md.exists()))
            row = {
                "dir": entry.name,
                "name": skill_name,
                "frontmatter_tokens": fm_tok,
                "calls": calls,
                "is_symlink": is_link,
                "broken_symlink": broken_link,
                "externally_referenced": bool(ext_ref_paths),
                "external_refs": ext_ref_paths,
                "protected": protected,
                "archive_candidate": eligible,
            }
            skill_rows.append(row)
            if eligible:
                archive_skill_candidates.append(row)

    agents_dir = home / ".claude" / "agents"
    agent_rows: List[Dict[str, Any]] = []
    archive_agent_candidates: List[Dict[str, Any]] = []
    if agents_dir.exists():
        for entry in sorted(agents_dir.iterdir()):
            if entry.name.startswith(".") or not entry.is_file() or entry.suffix != ".md":
                continue
            aname, fm, _ = parse_frontmatter(entry)
            fm_tok = est_tokens(fm)
            calls = agent_calls.get(entry.stem, 0) or agent_calls.get(aname, 0)
            eligible = calls == 0
            row = {
                "file": entry.name,
                "name": aname,
                "frontmatter_tokens": fm_tok,
                "calls": calls,
                "archive_candidate": eligible,
            }
            agent_rows.append(row)
            if eligible:
                archive_agent_candidates.append(row)

    plugins = _inspect_plugins(home, tool_calls, skill_calls)

    # Top MEMORY.md sizes
    mem_rows: List[Dict[str, Any]] = []
    for p_str in glob.glob(str(home / ".claude" / "projects" / "*" / "memory" / "MEMORY.md")):
        p = Path(p_str)
        try:
            txt = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        mem_rows.append({"project": p.parent.parent.name, "tokens": est_tokens(txt), "chars": len(txt)})
    mem_rows.sort(key=lambda r: -r["tokens"])

    # Codex & agy skill counts
    codex_skills_count = 0
    for d in (home / ".codex" / "skills", home / ".agents" / "skills"):
        if d.exists():
            codex_skills_count += sum(1 for p in d.iterdir() if not p.name.startswith(".") and (p / "SKILL.md").exists())
    agy_skills_count = 0
    g_skills = home / ".gemini" / "skills"
    if g_skills.exists():
        agy_skills_count = sum(1 for p in g_skills.iterdir() if not p.name.startswith(".") and (p / "SKILL.md").exists())

    latest_t1 = _inspect_latest_turn1(usage["latest_main_file"])

    return {
        "since": cutoff.isoformat(),
        "claude_skills": {
            "total": len(skill_rows),
            "total_frontmatter_tokens": sum(r["frontmatter_tokens"] for r in skill_rows),
            "archive_candidates": len(archive_skill_candidates),
            "archive_candidate_tokens": sum(r["frontmatter_tokens"] for r in archive_skill_candidates),
            "rows": skill_rows,
        },
        "claude_agents": {
            "total": len(agent_rows),
            "total_frontmatter_tokens": sum(r["frontmatter_tokens"] for r in agent_rows),
            "archive_candidates": len(archive_agent_candidates),
            "archive_candidate_tokens": sum(r["frontmatter_tokens"] for r in archive_agent_candidates),
            "rows": agent_rows,
        },
        "plugins": plugins,
        "top_memory_md": mem_rows[:5],
        "codex_local_skills": codex_skills_count,
        "agy_local_skills": agy_skills_count,
        "latest_turn1": latest_t1,
        "detected_next_vercel_projects": _detect_vercel_projects(home),
    }


def format_xray_report(data: Dict[str, Any]) -> str:
    """Format Turn-1 X-ray results into a concise terminal report."""
    cs = data["claude_skills"]
    ca = data["claude_agents"]
    lines = [
        f"=== Turn-1 Payload X-Ray (since {data['since'][:10]}) ===",
        f"Claude Global Skills : {cs['total']} active (~{cs['total_frontmatter_tokens']:,} tok) -> {cs['archive_candidates']} zero-call candidates (~{cs['archive_candidate_tokens']:,} tok/turn)",
        f"Claude Global Agents : {ca['total']} active (~{ca['total_frontmatter_tokens']:,} tok) -> {ca['archive_candidates']} zero-call candidates (~{ca['archive_candidate_tokens']:,} tok/turn)",
    ]
    if data["plugins"]:
        lines.append("Claude Plugins:")
        for p in data["plugins"]:
            st = "ON" if p["enabled"] else "OFF"
            lines.append(
                f"  - [{st:3s}] {p['id']}: skills={p['skills']} agents={p['agents']} fm~{p['frontmatter_tokens']:,} tok | used: skill={p['skill_calls']} mcp={p['mcp_calls']}"
            )
    lt = data.get("latest_turn1") or {}
    if lt.get("turn1_actual_tokens"):
        lines.append(
            f"Latest Main Session Turn-1: {lt['turn1_actual_tokens']:,} tok | deferred_tools={lt.get('deferred_tools_total', 0)} {lt.get('deferred_tools_by_prefix', {})}"
        )
    if data["top_memory_md"]:
        mem_s = ", ".join(f"{m['project'][:28]}(~{m['tokens']:,}t)" for m in data["top_memory_md"][:3])
        lines.append(f"Largest MEMORY.md: {mem_s}")
    lines.append(f"Other global skills: Codex={data['codex_local_skills']}, Antigravity(agy)={data['agy_local_skills']}")
    if data["detected_next_vercel_projects"]:
        lines.append(f"Detected Next/Vercel projects (for local plugin scoping): {len(data['detected_next_vercel_projects'])}")
    return "\n".join(lines)
