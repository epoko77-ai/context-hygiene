"""End-to-end smoke test against an *installed* context-hygiene (wheel), not the source tree.

Run it with the interpreter that has the wheel installed, from outside the repository, in
isolated mode so the checkout cannot shadow the installed package:

    cd "$(mktemp -d)" && /path/to/venv/bin/python -I /path/to/repo/tests/smoke_installed.py

It is deliberately not named test_*.py, so `unittest discover` (which imports the source tree)
does not pick it up.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path


def run_cli(*args: str) -> subprocess.CompletedProcess:
    proc = subprocess.run(
        [sys.executable, "-I", "-m", "context_hygiene", *args],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        sys.stderr.write(f"$ context-hygiene {' '.join(args)}\n{proc.stdout}\n{proc.stderr}\n")
        raise SystemExit(f"FAIL: `{' '.join(args)}` exited {proc.returncode}")
    return proc


def check(cond: bool, msg: str) -> None:
    if not cond:
        raise SystemExit(f"FAIL: {msg}")
    print(f"ok   {msg}")


def main() -> None:
    import context_hygiene

    pkg_dir = Path(context_hygiene.__file__).resolve().parent
    check(Path(sys.prefix).resolve() in pkg_dir.parents, f"imported from installed copy ({pkg_dir})")
    for rel in ("rules/context-hygiene.en.md", "rules/context-hygiene.ko.md", "skill/SKILL.md"):
        check((pkg_dir / "_data" / rel).is_file(), f"wheel ships _data/{rel}")

    with tempfile.TemporaryDirectory() as td:
        home = Path(td)
        skill = home / ".claude" / "skills" / "dead-skill"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text("---\nname: dead-skill\ndescription: Unused\n---\n", encoding="utf-8")
        agents = home / ".claude" / "agents"
        agents.mkdir(parents=True)
        (agents / "dead-agent.md").write_text("---\nname: dead-agent\ndescription: Unused\n---\n", encoding="utf-8")
        claude_md = home / "CLAUDE.md"
        claude_md.write_text("# Home\n", encoding="utf-8")

        for lang in ("en", "ko"):
            run_cli("apply", "--home", str(home), "--dry-run", "--lang", lang)
        check(skill.exists(), "dry-run moved nothing")

        res = json.loads(run_cli("apply", "--home", str(home), "--lang", "ko").stdout)
        check(res["moved_skills_count"] == 1 and res["moved_agents_count"] == 1, "apply archived 1 skill + 1 agent")
        check(not skill.exists() and (home / ".claude" / "skills-archive" / "dead-skill").exists(), "skill is in archive")
        check("컨텍스트 위생" in claude_md.read_text(encoding="utf-8"), "ko rule written to CLAUDE.md")

        manifest = json.loads((home / ".ai-rules" / "backups" / "latest" / "manifest.json").read_text(encoding="utf-8"))
        check(len(manifest["moved_skills"]) == 1 and len(manifest["moved_agents"]) == 1, "manifest records both moves")

        rb = json.loads(run_cli("rollback", "latest", "--home", str(home)).stdout)
        check(rb["restored_skills"] == 1 and rb["restored_agents"] == 1, "rollback latest restored 1 skill + 1 agent")
        check((skill / "SKILL.md").exists() and (agents / "dead-agent.md").exists(), "originals are back in place")
        check(claude_md.read_text(encoding="utf-8") == "# Home\n", "CLAUDE.md restored byte-for-byte")
        check(not (home / ".ai-rules" / "context-hygiene.md").exists(), "shared rule created by apply is removed")

        run_cli("install-skill", "--home", str(home), "--agents", "claude")
        check((home / ".claude" / "skills" / "context-hygiene" / "SKILL.md").is_file(), "install-skill works")

    print("PASS: installed-wheel apply -> rollback smoke test")


if __name__ == "__main__":
    main()
