import datetime
import json
import os
import tempfile
import unittest
from pathlib import Path

from context_hygiene.control import apply_hygiene, get_status, install_skill, restore_item, rollback


class TestControl(unittest.TestCase):
    def test_full_apply_restore_rollback_roundtrip(self) -> None:
        cutoff = datetime.datetime(2026, 11, 1, 0, 0, tzinfo=datetime.timezone.utc)
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            sk_dir = home / ".claude" / "skills"
            ag_dir = home / ".claude" / "agents"
            g_sk_dir = home / ".gemini" / "skills"
            g_cfg_dir = home / ".gemini" / "config"
            codex_dir = home / ".codex"
            proj_app = home / "web-app"
            for d in (sk_dir, ag_dir, g_sk_dir, g_cfg_dir, codex_dir, proj_app / ".claude"):
                d.mkdir(parents=True)

            # Original files
            orig_settings = json.dumps(
                {
                    "enabledPlugins": {"noisy-plugin@mkt": True, "core@mkt": True},
                    "hooks": {},
                },
                indent=2,
            ) + "\n"
            (home / ".claude" / "settings.json").write_text(orig_settings, encoding="utf-8")

            orig_claude_md = "# Home\n\nExisting rule.\n"
            (home / "CLAUDE.md").write_text(orig_claude_md, encoding="utf-8")

            orig_proj_local = json.dumps({"permissions": {"allow": ["Read"]}}, indent=2) + "\n"
            (proj_app / ".claude" / "settings.local.json").write_text(orig_proj_local, encoding="utf-8")

            # Skills & agents
            (sk_dir / "dead-skill").mkdir()
            (sk_dir / "dead-skill" / "SKILL.md").write_text("---\nname: dead-skill\ndescription: Unused\n---\n", encoding="utf-8")

            (sk_dir / "linked-skill").mkdir()
            (sk_dir / "linked-skill" / "SKILL.md").write_text("---\nname: linked-skill\ndescription: Linked\n---\n", encoding="utf-8")
            os.symlink(str(sk_dir / "linked-skill"), str(g_sk_dir / "linked-skill"))

            (ag_dir / "dead-agent.md").write_text("---\nname: dead-agent\ndescription: Unused\n---\n", encoding="utf-8")

            # 1. Dry-run makes zero changes
            dry = apply_hygiene(
                home,
                cutoff,
                disable_plugins=["noisy-plugin@mkt"],
                keep_plugin_in=[proj_app],
                dry_run=True,
            )
            self.assertTrue(dry["dry_run"])
            self.assertEqual(dry["archive_skills"], ["dead-skill"])
            self.assertTrue((sk_dir / "dead-skill").exists())
            self.assertFalse((home / ".codex" / "AGENTS.md").exists())

            # 2. Real apply
            res = apply_hygiene(
                home,
                cutoff,
                lang="en",
                disable_plugins=["noisy-plugin@mkt"],
                keep_plugin_in=[proj_app],
                dry_run=False,
            )
            self.assertEqual(res["moved_skills_count"], 1)
            self.assertEqual(res["moved_agents_count"], 1)
            self.assertEqual(res["broken_symlinks"], [])
            self.assertFalse((sk_dir / "dead-skill").exists())
            self.assertTrue((home / ".claude" / "skills-archive" / "dead-skill").exists())
            self.assertTrue((sk_dir / "linked-skill").exists())
            self.assertTrue((home / ".codex" / "AGENTS.md").exists())
            self.assertTrue((home / ".gemini" / "config" / "GEMINI.md").exists())

            # Local plugin enabled in proj_app while disabled globally
            gs = json.loads((home / ".claude" / "settings.json").read_text(encoding="utf-8"))
            self.assertFalse(gs["enabledPlugins"]["noisy-plugin@mkt"])
            self.assertTrue(gs["enabledPlugins"]["core@mkt"])
            ps = json.loads((proj_app / ".claude" / "settings.local.json").read_text(encoding="utf-8"))
            self.assertTrue(ps["enabledPlugins"]["noisy-plugin@mkt"])

            # Idempotent rule & hook re-apply does not duplicate
            apply_hygiene(home, cutoff, lang="en", archive_unused=False, dry_run=False)
            claude_txt = (home / "CLAUDE.md").read_text(encoding="utf-8")
            self.assertEqual(claude_txt.count("<!-- context-hygiene:start -->"), 1)

            # 3. Single item restore
            restore_item(home, "skill", "dead-skill")
            self.assertTrue((sk_dir / "dead-skill").exists())

            # 4. Rollback to first snapshot restores exact original state
            st = get_status(home)
            first_snap = st["snapshots"][0]
            rb = rollback(home, first_snap)
            self.assertEqual(rb["broken_symlinks"], [])
            self.assertEqual((home / ".claude" / "settings.json").read_text(encoding="utf-8"), orig_settings)
            self.assertEqual((home / "CLAUDE.md").read_text(encoding="utf-8"), orig_claude_md)
            self.assertEqual((proj_app / ".claude" / "settings.local.json").read_text(encoding="utf-8"), orig_proj_local)
            self.assertTrue((sk_dir / "dead-skill").exists())
            self.assertTrue((ag_dir / "dead-agent.md").exists())
            self.assertFalse((home / ".codex" / "AGENTS.md").exists())
            self.assertFalse((home / ".gemini" / "config" / "GEMINI.md").exists())

    def test_install_skill_targets(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            paths = install_skill(home, ["claude", "codex", "agy"])
            self.assertEqual(len(paths), 3)
            for p in paths:
                self.assertTrue(p.exists())
                self.assertIn("context-hygiene", p.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
