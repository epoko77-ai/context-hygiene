"""Backup, apply, rollback, single-item restore, status, and skill installer."""

from __future__ import annotations

import datetime
import json
import os
import re
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from .utils import collect_external_symlink_targets, find_broken_symlinks
from .xray import run_xray

RULE_START = "<!-- context-hygiene:start -->"
RULE_END = "<!-- context-hygiene:end -->"


def _resource_path(*parts: str) -> Path:
    """Locate a bundled data file: installed wheel (`context_hygiene/_data/`) first, then a source checkout."""
    pkg_dir = Path(__file__).resolve().parent
    candidates = [pkg_dir / "_data", pkg_dir.parent]
    for base in candidates:
        p = base.joinpath(*parts)
        if p.is_file():
            return p
    raise FileNotFoundError(
        f"context-hygiene data file missing: {'/'.join(parts)} "
        f"(looked in {', '.join(str(c) for c in candidates)}). Reinstall context-hygiene."
    )


def load_rule_text(lang: str = "en") -> str:
    fname = "context-hygiene.ko.md" if lang == "ko" else "context-hygiene.en.md"
    return _resource_path("rules", fname).read_text(encoding="utf-8").strip()


def _read_json_object(path: Path) -> Dict[str, Any]:
    """Read a JSON object file; a missing file is an empty object, anything unparsable is an error."""
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Cannot parse {path}: {exc}. Fix the file and re-run apply.") from exc
    if not isinstance(data, dict):
        raise ValueError(f"Expected a JSON object in {path}, got {type(data).__name__}. Fix the file and re-run apply.")
    return data


def _write_manifest(path: Path, manifest: Dict[str, Any]) -> None:
    path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _upsert_marked_rule(target: Path, rule_body: str) -> None:
    block = f"{RULE_START}\n{rule_body.strip()}\n{RULE_END}\n"
    if target.exists():
        orig = target.read_text(encoding="utf-8", errors="replace")
        pattern = re.compile(re.escape(RULE_START) + r".*?" + re.escape(RULE_END) + r"\n?", re.DOTALL)
        if pattern.search(orig):
            updated = pattern.sub(block, orig, count=1)
        else:
            sep = "" if (not orig or orig.endswith("\n\n")) else ("\n" if orig.endswith("\n") else "\n\n")
            updated = orig + sep + block
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        updated = block
    target.write_text(updated, encoding="utf-8")


def _backups_dir(home: Path) -> Path:
    return home / ".ai-rules" / "backups"


def _latest_link(home: Path) -> Path:
    return _backups_dir(home) / "latest"


def _shared_rule_path(home: Path) -> Path:
    return home / ".ai-rules" / "context-hygiene.md"


def create_backup(home: Path, extra_paths: Optional[List[Path]] = None) -> Path:
    """Capture a full timestamped pre-change backup snapshot under <home>/.ai-rules/backups/."""
    bdir = _backups_dir(home)
    bdir.mkdir(parents=True, exist_ok=True)
    ts = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    snap_dir = bdir / ts
    if snap_dir.exists():
        ts = datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        snap_dir = bdir / ts
    files_dir = snap_dir / "files"
    files_dir.mkdir(parents=True, exist_ok=True)

    targets: List[tuple[str, Path]] = [
        ("claude_settings", home / ".claude" / "settings.json"),
        ("claude_md", home / "CLAUDE.md"),
        ("codex_agents_md", home / ".codex" / "AGENTS.md"),
        ("gemini_md", home / ".gemini" / "config" / "GEMINI.md"),
        # Written by apply step 4; back it up so rollback restores (or removes) it as well.
        ("shared_rule", _shared_rule_path(home)),
    ]
    for idx, ep in enumerate(extra_paths or []):
        targets.append((f"extra_{idx}", ep))

    backed_up = []
    for key, src in targets:
        rec: Dict[str, Any] = {
            "key": key,
            "original_path": str(src),
            "backup_rel": f"files/{key}",
            "existed": False,
        }
        try:
            exists = src.exists() or src.is_symlink()
        except PermissionError as exc:
            rec["permission_error"] = str(exc)
            exists = False
        if exists:
            rec["existed"] = True
            try:
                shutil.copy2(src, files_dir / key)
            except PermissionError as exc:
                rec["permission_error"] = str(exc)
        backed_up.append(rec)

    manifest = {
        "timestamp": ts,
        "created_at": datetime.datetime.now().isoformat(),
        "snapshot_dir": str(snap_dir),
        "backed_up_files": backed_up,
        "created_files": [],
        "moved_skills": [],
        "moved_agents": [],
    }
    (snap_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    latest = _latest_link(home)
    if latest.is_symlink() or latest.exists():
        latest.unlink()
    latest.symlink_to(snap_dir.name)
    return snap_dir


def _hook_entry(mode: str, lang: str) -> Dict[str, Any]:
    cmd = f"python3 -m context_hygiene hook {mode} --lang {lang}"
    return {"type": "command", "command": cmd, "timeout": 5}


def _ensure_hook_installed(settings: Dict[str, Any], event: str, mode: str, lang: str, matcher: Optional[str] = None) -> bool:
    hooks = settings.setdefault("hooks", {})
    groups = hooks.setdefault(event, [])
    needle = f"context_hygiene hook {mode}"
    for grp in groups:
        if not isinstance(grp, dict):
            continue
        for h in grp.get("hooks", []):
            if isinstance(h, dict) and needle in str(h.get("command") or ""):
                return False
    entry = _hook_entry(mode, lang)
    if matcher is None:
        if groups and isinstance(groups[0], dict) and "matcher" not in groups[0]:
            groups[0].setdefault("hooks", []).append(entry)
        else:
            groups.append({"hooks": [entry]})
    else:
        matched = None
        for grp in groups:
            if isinstance(grp, dict) and grp.get("matcher") == matcher:
                matched = grp
                break
        if matched is not None:
            matched.setdefault("hooks", []).append(entry)
        else:
            groups.append({"matcher": matcher, "hooks": [entry]})
    return True


def apply_hygiene(
    home: Path,
    cutoff: datetime.datetime,
    *,
    lang: str = "en",
    archive_unused: bool = True,
    keep_skills: Optional[Set[str]] = None,
    keep_agents: Optional[Set[str]] = None,
    disable_plugins: Optional[List[str]] = None,
    keep_plugin_in: Optional[List[Path]] = None,
    install_hook: bool = True,
    apply_rules: Optional[List[str]] = None,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """Apply zero-quality-loss context hygiene settings with full pre-change backup."""
    xray = run_xray(home, cutoff, keep_skills=keep_skills)
    ext_refs = collect_external_symlink_targets(home)
    keep_sk = set(keep_skills or ())
    keep_ag = set(keep_agents or ())
    target_rules = set(apply_rules or ("claude", "codex", "agy"))

    skill_candidates = [
        r["dir"]
        for r in xray["claude_skills"]["rows"]
        if archive_unused and r["archive_candidate"] and r["dir"] not in keep_sk
    ]
    agent_candidates = [
        r["file"]
        for r in xray["claude_agents"]["rows"]
        if archive_unused and r["archive_candidate"] and r["file"] not in keep_ag and Path(r["file"]).stem not in keep_ag
    ]

    keep_proj_settings = [(p / ".claude" / "settings.local.json") for p in (keep_plugin_in or [])]

    plan_summary: Dict[str, Any] = {
        "dry_run": dry_run,
        "archive_skills": skill_candidates,
        "archive_agents": agent_candidates,
        "disable_plugins": list(disable_plugins or []),
        "keep_plugin_projects": [str(p) for p in (keep_plugin_in or [])],
        "install_hook": install_hook,
        "rules": sorted(target_rules),
        "warnings": [],
    }

    # 0. Preflight: load everything later steps need before anything is backed up or moved,
    #    so a broken install or unparsable settings file aborts with zero changes.
    rule_text = load_rule_text(lang)
    settings_path = home / ".claude" / "settings.json"
    settings_existed = settings_path.exists()
    sdata = _read_json_object(settings_path)
    proj_settings = (
        [(lp, lp.exists(), _read_json_object(lp)) for lp in keep_proj_settings] if disable_plugins else []
    )

    if dry_run:
        return plan_summary

    snap_dir = create_backup(home, extra_paths=keep_proj_settings)
    manifest_path = snap_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    # 1. Archive unused skills & agents safely. Each move is journaled to the manifest *before*
    #    it happens, so `rollback` can undo it even if a later step (or the process) dies.
    #    A journaled move that never ran is a no-op on rollback (dst missing / src present).
    skills_dir = home / ".claude" / "skills"
    skills_arch = home / ".claude" / "skills-archive"
    agents_dir = home / ".claude" / "agents"
    agents_arch = home / ".claude" / "agents-archive"

    if skill_candidates:
        skills_arch.mkdir(parents=True, exist_ok=True)
    for name in skill_candidates:
        src = skills_dir / name
        if not (src.exists() or src.is_symlink()):
            continue
        if os.path.realpath(src) in ext_refs:
            continue
        dst = skills_arch / name
        if dst.exists() or dst.is_symlink():
            plan_summary["warnings"].append(f"Skipped skill {name}: already in archive")
            continue
        manifest["moved_skills"].append({"name": name, "src": str(src), "dst": str(dst)})
        _write_manifest(manifest_path, manifest)
        shutil.move(str(src), str(dst))

    if agent_candidates:
        agents_arch.mkdir(parents=True, exist_ok=True)
    for fname in agent_candidates:
        src = agents_dir / fname
        if not src.exists():
            continue
        dst = agents_arch / fname
        if dst.exists():
            plan_summary["warnings"].append(f"Skipped agent {fname}: already in archive")
            continue
        manifest["moved_agents"].append({"name": fname, "src": str(src), "dst": str(dst)})
        _write_manifest(manifest_path, manifest)
        shutil.move(str(src), str(dst))

    # 2. Update ~/.claude/settings.json (plugins & hook); contents were parsed in preflight
    if not settings_existed:
        settings_path.parent.mkdir(parents=True, exist_ok=True)
        manifest["created_files"].append(str(settings_path))

    if disable_plugins:
        ep = sdata.setdefault("enabledPlugins", {})
        for pid in disable_plugins:
            ep[pid] = False

    if install_hook:
        _ensure_hook_installed(sdata, "UserPromptSubmit", "userprompt", lang)
        _ensure_hook_installed(sdata, "PostToolUse", "posttooluse", lang)

    settings_path.write_text(json.dumps(sdata, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # 3. Preserve disabled plugins locally in specified projects
    if disable_plugins and keep_proj_settings:
        for lp, existed, pdata in proj_settings:
            if not existed:
                lp.parent.mkdir(parents=True, exist_ok=True)
                manifest["created_files"].append(str(lp))
            pep = pdata.setdefault("enabledPlugins", {})
            for pid in disable_plugins:
                pep[pid] = True
            lp.write_text(json.dumps(pdata, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # 4. Write shared rule + apply to selected tool rule files (rule_text loaded in preflight)
    shared_rule = _shared_rule_path(home)
    shared_rule.parent.mkdir(parents=True, exist_ok=True)
    shared_rule.write_text(rule_text + "\n", encoding="utf-8")

    rule_targets = {
        "claude": home / "CLAUDE.md",
        "codex": home / ".codex" / "AGENTS.md",
        "agy": home / ".gemini" / "config" / "GEMINI.md",
    }
    for key in sorted(target_rules):
        rt = rule_targets.get(key)
        if rt is None:
            continue
        try:
            existed = rt.exists()
            _upsert_marked_rule(rt, rule_text)
            if not existed and str(rt) not in manifest["created_files"]:
                manifest["created_files"].append(str(rt))
        except PermissionError as exc:
            plan_summary["warnings"].append(f"Permission denied writing {rt}: {exc}")

    _write_manifest(manifest_path, manifest)
    plan_summary["snapshot_dir"] = str(snap_dir)
    plan_summary["moved_skills_count"] = len(manifest["moved_skills"])
    plan_summary["moved_agents_count"] = len(manifest["moved_agents"])
    plan_summary["broken_symlinks"] = find_broken_symlinks(home)
    return plan_summary


def _resolve_snapshot(home: Path, snapshot: str) -> Path:
    bdir = _backups_dir(home)
    if snapshot == "latest":
        latest = _latest_link(home)
        if latest.is_symlink() or latest.exists():
            return latest.resolve()
        snaps = sorted(
            [p for p in bdir.iterdir() if p.is_dir() and not p.is_symlink() and (p / "manifest.json").exists()],
            key=lambda p: p.name,
        )
        if not snaps:
            raise FileNotFoundError(f"No snapshots found in {bdir}")
        return snaps[-1]
    cand = bdir / snapshot
    if not cand.exists():
        raise FileNotFoundError(f"Snapshot not found: {cand}")
    return cand


def rollback(home: Path, snapshot: str = "latest") -> Dict[str, Any]:
    """Restore files and archived skills/agents exactly from a snapshot manifest."""
    snap_dir = _resolve_snapshot(home, snapshot)
    manifest = json.loads((snap_dir / "manifest.json").read_text(encoding="utf-8"))

    restored_skills = 0
    for item in manifest.get("moved_skills", []):
        src, dst = Path(item["src"]), Path(item["dst"])
        if (dst.exists() or dst.is_symlink()) and not (src.exists() or src.is_symlink()):
            src.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(dst), str(src))
            restored_skills += 1

    restored_agents = 0
    for item in manifest.get("moved_agents", []):
        src, dst = Path(item["src"]), Path(item["dst"])
        if (dst.exists() or dst.is_symlink()) and not (src.exists() or src.is_symlink()):
            src.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(dst), str(src))
            restored_agents += 1

    restored_files = []
    removed_files = []
    warnings = []
    handled = set()

    for rec in manifest.get("backed_up_files", []):
        orig = Path(rec["original_path"])
        handled.add(str(orig))
        if rec.get("existed"):
            bak = snap_dir / rec["backup_rel"]
            if bak.exists():
                orig.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(bak, orig)
                restored_files.append(str(orig))
        else:
            try:
                if orig.exists() or orig.is_symlink():
                    orig.unlink()
                    removed_files.append(str(orig))
            except PermissionError as exc:
                warnings.append(f"Permission denied removing {orig}: {exc}")

    for cp_str in manifest.get("created_files", []):
        if cp_str in handled:
            continue
        cp = Path(cp_str)
        try:
            if cp.exists() or cp.is_symlink():
                cp.unlink()
                removed_files.append(str(cp))
        except PermissionError as exc:
            warnings.append(f"Permission denied removing {cp}: {exc}")

    return {
        "snapshot_dir": str(snap_dir),
        "restored_skills": restored_skills,
        "restored_agents": restored_agents,
        "restored_files": restored_files,
        "removed_files": removed_files,
        "broken_symlinks": find_broken_symlinks(home),
        "warnings": warnings,
    }


def restore_item(home: Path, kind: str, name: str) -> Path:
    """Restore a single skill or agent from its archive directory."""
    if kind == "skill":
        src_dir = home / ".claude" / "skills-archive"
        dst_dir = home / ".claude" / "skills"
        item_name = name
    elif kind == "agent":
        src_dir = home / ".claude" / "agents-archive"
        dst_dir = home / ".claude" / "agents"
        item_name = name if name.endswith(".md") else f"{name}.md"
    else:
        raise ValueError(f"Unsupported kind: {kind}")

    src = src_dir / item_name
    dst = dst_dir / item_name
    if not (src.exists() or src.is_symlink()):
        raise FileNotFoundError(f"Not found in archive: {src}")
    if dst.exists() or dst.is_symlink():
        raise FileExistsError(f"Already active: {dst}")
    dst_dir.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src), str(dst))
    return dst


def get_status(home: Path) -> Dict[str, Any]:
    """Return current status across skills, agents, plugins, rules, snapshots, and symlinks."""
    def _count(p: Path) -> int:
        return sum(1 for x in p.iterdir() if not x.name.startswith(".")) if p.exists() else 0

    bdir = _backups_dir(home)
    snaps = (
        sorted([p.name for p in bdir.iterdir() if p.is_dir() and not p.is_symlink() and (p / "manifest.json").exists()])
        if bdir.exists()
        else []
    )
    rules_status: Dict[str, str] = {}
    for label, rp in [
        ("shared", _shared_rule_path(home)),
        ("claude", home / "CLAUDE.md"),
        ("codex", home / ".codex" / "AGENTS.md"),
        ("agy", home / ".gemini" / "config" / "GEMINI.md"),
    ]:
        try:
            rules_status[label] = f"present ({rp.stat().st_size}B)" if rp.exists() else "missing"
        except PermissionError:
            rules_status[label] = "permission_denied"

    settings_path = home / ".claude" / "settings.json"
    enabled_plugins: Dict[str, bool] = {}
    if settings_path.exists():
        try:
            enabled_plugins = json.loads(settings_path.read_text(encoding="utf-8")).get("enabledPlugins") or {}
        except (OSError, json.JSONDecodeError):
            pass

    return {
        "home": str(home),
        "claude_skills_active": _count(home / ".claude" / "skills"),
        "claude_skills_archived": _count(home / ".claude" / "skills-archive"),
        "claude_agents_active": _count(home / ".claude" / "agents"),
        "claude_agents_archived": _count(home / ".claude" / "agents-archive"),
        "enabled_plugins": enabled_plugins,
        "rules": rules_status,
        "snapshots": snaps,
        "broken_symlinks": find_broken_symlinks(home),
    }


def install_skill(home: Path, agents: List[str]) -> List[Path]:
    """Install the ultra-thin skill/SKILL.md wrapper into selected agent skill directories."""
    content = _resource_path("skill", "SKILL.md").read_text(encoding="utf-8")
    target_map = {
        "claude": home / ".claude" / "skills" / "context-hygiene" / "SKILL.md",
        "codex": home / ".codex" / "skills" / "context-hygiene" / "SKILL.md",
        "agy": home / ".gemini" / "skills" / "context-hygiene" / "SKILL.md",
    }
    installed: List[Path] = []
    for agent in agents:
        dst = target_map.get(agent)
        if dst is None:
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(content, encoding="utf-8")
        installed.append(dst)
    return installed
