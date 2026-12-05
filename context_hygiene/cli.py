"""CLI entry point for context-hygiene."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional

from . import __version__
from .audit import format_audit_report, run_audit
from .control import apply_hygiene, get_status, install_skill, restore_item, rollback
from .hook import main_hook
from .report import format_scorecard
from .utils import parse_since, resolve_home
from .xray import format_xray_report, run_xray


def _build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="context-hygiene",
        description="Zero-LLM Turn-1 X-ray, prompt-cache optimizer, and 100%-reversible guard.",
    )
    ap.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    # scan (hero command: audit + xray + one-screen scorecard)
    p_sc = sub.add_parser("scan", help="Run audit + Turn-1 X-ray and print a one-screen scorecard.")
    p_sc.add_argument("--since", help="Start date YYYY-MM-DD (local time).")
    p_sc.add_argument("--days", type=int, default=None, help="Lookback window in days (default: 30).")
    p_sc.add_argument("--json", action="store_true", help="Output combined JSON.")
    p_sc.add_argument("--home", help="Override home directory.")

    # audit
    p_aud = sub.add_parser("audit", help="Aggregate token & prompt-cache usage across Claude, Codex, and agy.")
    p_aud.add_argument("--since", help="Start date YYYY-MM-DD (local time).")
    p_aud.add_argument("--days", type=int, default=None, help="Lookback window in days (default: 30).")
    p_aud.add_argument("--json", action="store_true", help="Output raw JSON.")
    p_aud.add_argument("--home", help="Override home directory.")

    # xray
    p_xr = sub.add_parser("xray", help="Inspect Turn-1 payload bloat and zero-call skills/agents/plugins.")
    p_xr.add_argument("--since", help="Start date YYYY-MM-DD (local time).")
    p_xr.add_argument("--days", type=int, default=None, help="Lookback window in days (default: 30).")
    p_xr.add_argument("--card", action="store_true", help="Also print the one-screen ASCII scorecard.")
    p_xr.add_argument("--json", action="store_true", help="Output raw JSON.")
    p_xr.add_argument("--home", help="Override home directory.")

    # apply
    p_ap = sub.add_parser("apply", help="Apply zero-quality-loss hygiene with full pre-change backup.")
    p_ap.add_argument("--dry-run", action="store_true", help="Preview changes without modifying disk.")
    p_ap.add_argument("--lang", choices=["en", "ko"], default="en", help="Language for rules and hook messages.")
    p_ap.add_argument("--since", help="Lookback start date YYYY-MM-DD.")
    p_ap.add_argument("--days", type=int, default=None, help="Lookback window in days (default: 30).")
    p_ap.add_argument("--no-archive", action="store_true", help="Do not archive zero-call skills or agents.")
    p_ap.add_argument("--keep-skill", action="append", default=[], help="Skill name to keep active (repeatable).")
    p_ap.add_argument("--keep-agent", action="append", default=[], help="Agent name to keep active (repeatable).")
    p_ap.add_argument("--disable-plugin", action="append", default=[], help="Plugin ID to disable globally (repeatable).")
    p_ap.add_argument("--keep-plugin-in", action="append", default=[], help="Project dir to keep disabled plugin enabled locally (repeatable).")
    p_ap.add_argument("--no-hook", action="store_true", help="Skip installing Claude Code hooks.")
    p_ap.add_argument("--rules", default="claude,codex,agy", help="Comma-separated rule targets: claude,codex,agy.")
    p_ap.add_argument("--home", help="Override home directory.")

    # rollback
    p_rb = sub.add_parser("rollback", help="Restore exact pre-change state from a backup snapshot.")
    p_rb.add_argument("snapshot", nargs="?", default="latest", help="Snapshot timestamp or 'latest'.")
    p_rb.add_argument("--home", help="Override home directory.")

    # restore
    p_rs = sub.add_parser("restore", help="Restore a single archived skill or agent.")
    grp = p_rs.add_mutually_exclusive_group(required=True)
    grp.add_argument("--skill", help="Skill directory name to restore.")
    grp.add_argument("--agent", help="Agent filename (with or without .md) to restore.")
    p_rs.add_argument("--home", help="Override home directory.")

    # status
    p_st = sub.add_parser("status", help="Show active/archived counts, rules, snapshots, and symlink health.")
    p_st.add_argument("--json", action="store_true", help="Output raw JSON.")
    p_st.add_argument("--home", help="Override home directory.")

    # install-skill
    p_is = sub.add_parser("install-skill", help="Install the thin SKILL.md wrapper into agent skill dirs.")
    p_is.add_argument("--agents", default="claude,codex,agy", help="Comma-separated targets: claude,codex,agy.")
    p_is.add_argument("--home", help="Override home directory.")

    # hook
    p_hk = sub.add_parser("hook", help="Run non-blocking Claude Code lifecycle hook handler.")
    p_hk.add_argument("hook_args", nargs=argparse.REMAINDER)

    return ap


def main(argv: Optional[List[str]] = None) -> int:
    # Fast-path hook so `context-hygiene hook ...` forwards flags cleanly
    if argv is None:
        argv = sys.argv[1:]
    if argv and argv[0] == "hook":
        return main_hook(argv[1:])

    ap = _build_parser()
    args = ap.parse_args(argv)

    if args.cmd == "hook":
        return main_hook(args.hook_args)

    home = resolve_home(getattr(args, "home", None))

    if args.cmd == "scan":
        cutoff = parse_since(args.since, args.days)
        audit_data = run_audit(home, cutoff)
        xray_data = run_xray(home, cutoff)
        if args.json:
            print(json.dumps({"audit": audit_data, "xray": xray_data}, indent=2, ensure_ascii=False))
        else:
            print(format_scorecard(audit_data, xray_data))
        return 0

    if args.cmd == "audit":
        cutoff = parse_since(args.since, args.days)
        data = run_audit(home, cutoff)
        if args.json:
            print(json.dumps(data, indent=2, ensure_ascii=False))
        else:
            print(format_audit_report(data))
        return 0

    if args.cmd == "xray":
        cutoff = parse_since(args.since, args.days)
        data = run_xray(home, cutoff)
        if args.json:
            print(json.dumps(data, indent=2, ensure_ascii=False))
        else:
            print(format_xray_report(data))
            if args.card:
                print("")
                print(format_scorecard(run_audit(home, cutoff), data))
        return 0

    if args.cmd == "apply":
        cutoff = parse_since(args.since, args.days)
        rules = [x.strip() for x in args.rules.split(",") if x.strip()]
        keep_dirs = [Path(p).expanduser().resolve() for p in args.keep_plugin_in]
        res = apply_hygiene(
            home,
            cutoff,
            lang=args.lang,
            archive_unused=not args.no_archive,
            keep_skills=set(args.keep_skill),
            keep_agents=set(args.keep_agent),
            disable_plugins=args.disable_plugin,
            keep_plugin_in=keep_dirs,
            install_hook=not args.no_hook,
            apply_rules=rules,
            dry_run=args.dry_run,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0

    if args.cmd == "rollback":
        res = rollback(home, args.snapshot)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0 if not res["broken_symlinks"] else 1

    if args.cmd == "restore":
        if args.skill:
            dst = restore_item(home, "skill", args.skill)
        else:
            dst = restore_item(home, "agent", args.agent)
        print(f"Restored: {dst}")
        return 0

    if args.cmd == "status":
        st = get_status(home)
        if args.json:
            print(json.dumps(st, indent=2, ensure_ascii=False))
        else:
            print(json.dumps(st, indent=2, ensure_ascii=False))
        return 0 if not st["broken_symlinks"] else 1

    if args.cmd == "install-skill":
        agents = [x.strip() for x in args.agents.split(",") if x.strip()]
        paths = install_skill(home, agents)
        for p in paths:
            print(f"Installed skill: {p}")
        return 0

    return 1
