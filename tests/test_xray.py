import datetime
import json
import os
import tempfile
import unittest
from pathlib import Path

from context_hygiene.xray import run_xray


class TestXray(unittest.TestCase):
    def test_xray_candidates_and_external_symlink_protection(self) -> None:
        cutoff = datetime.datetime(2026, 11, 1, 0, 0, tzinfo=datetime.timezone.utc)
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            sk_dir = home / ".claude" / "skills"
            ag_dir = home / ".claude" / "agents"
            g_sk_dir = home / ".gemini" / "skills"
            proj_dir = home / ".claude" / "projects" / "demo"
            for d in (sk_dir, ag_dir, g_sk_dir, proj_dir):
                d.mkdir(parents=True)

            # 1. Active skill (invoked)
            (sk_dir / "used-skill").mkdir()
            (sk_dir / "used-skill" / "SKILL.md").write_text("---\nname: used-skill\ndescription: Used skill\n---\nBody\n", encoding="utf-8")

            # 2. Unused skill WITHOUT external symlink -> archive candidate
            (sk_dir / "unused-skill").mkdir()
            (sk_dir / "unused-skill" / "SKILL.md").write_text("---\nname: unused-skill\ndescription: Unused skill\n---\nBody\n", encoding="utf-8")

            # 3. Unused skill WITH external symlink from ~/.gemini/skills -> MUST BE PROTECTED
            (sk_dir / "shared-video").mkdir()
            (sk_dir / "shared-video" / "SKILL.md").write_text("---\nname: shared-video\ndescription: Shared video skill\n---\nBody\n", encoding="utf-8")
            os.symlink(str(sk_dir / "shared-video"), str(g_sk_dir / "shared-video"))

            # Agents: one used, one unused
            (ag_dir / "used-agent.md").write_text("---\nname: used-agent\ndescription: Used\n---\n", encoding="utf-8")
            (ag_dir / "unused-agent.md").write_text("---\nname: unused-agent\ndescription: Unused\n---\n", encoding="utf-8")

            # Codex remote plugin pack
            cpack = home / ".codex" / "plugins" / "cache" / "curated" / "google-drive" / "0.1.0" / "skills" / "gdrive-read"
            cpack.mkdir(parents=True)
            (cpack / "SKILL.md").write_text("---\nname: gdrive-read\n---\n", encoding="utf-8")

            # Heavy enabled Vercel plugin + matching Next project
            (home / "my-next-app").mkdir()
            (home / "my-next-app" / "next.config.ts").write_text("export default {};\n", encoding="utf-8")
            p_install = home / ".claude" / "plugins" / "cache" / "vercel" / "1.0.0"
            for i in range(10):
                sd = p_install / "skills" / f"vskill-{i}"
                sd.mkdir(parents=True)
                (sd / "SKILL.md").write_text("---\nname: v\ndescription: verbose vercel skill\n---\n", encoding="utf-8")
            (home / ".claude" / "settings.json").write_text(
                json.dumps({"enabledPlugins": {"vercel-plugin@mkt": True}}),
                encoding="utf-8",
            )
            (home / ".claude" / "plugins" / "installed_plugins.json").write_text(
                json.dumps({"plugins": {"vercel-plugin@mkt": [{"installPath": str(p_install)}]}}),
                encoding="utf-8",
            )

            # Session log showing Skill(used-skill), Agent(used-agent), one used MCP and one 0-call MCP
            log_lines = [
                {
                    "type": "attachment",
                    "attachment": {
                        "type": "deferred_tools_delta",
                        "addedNames": [
                            "Read",
                            "mcp__used_srv__fetch",
                            "mcp__idle_srv__ping",
                            "mcp__idle_srv__list",
                        ],
                    },
                },
                {
                    "timestamp": "2026-11-10T00:00:00Z",
                    "message": {
                        "model": "claude-opus-5-5",
                        "usage": {"input_tokens": 5, "cache_creation_input_tokens": 1000, "cache_read_input_tokens": 20000, "output_tokens": 50},
                        "content": [
                            {"type": "tool_use", "name": "Skill", "input": {"skill": "used-skill"}},
                            {"type": "tool_use", "name": "Agent", "input": {"subagent_type": "used-agent"}},
                            {"type": "tool_use", "name": "mcp__used_srv__fetch", "input": {}},
                        ],
                    },
                },
            ]
            (proj_dir / "s1.jsonl").write_text("\n".join(json.dumps(x) for x in log_lines) + "\n", encoding="utf-8")

            res = run_xray(home, cutoff)
            by_dir = {r["dir"]: r for r in res["claude_skills"]["rows"]}

            self.assertFalse(by_dir["used-skill"]["archive_candidate"])
            self.assertTrue(by_dir["unused-skill"]["archive_candidate"])
            self.assertTrue(by_dir["shared-video"]["externally_referenced"])
            self.assertFalse(by_dir["shared-video"]["archive_candidate"])

            by_ag = {r["file"]: r for r in res["claude_agents"]["rows"]}
            self.assertFalse(by_ag["used-agent.md"]["archive_candidate"])
            self.assertTrue(by_ag["unused-agent.md"]["archive_candidate"])

            self.assertEqual(res["latest_turn1"]["turn1_actual_tokens"], 21005)
            self.assertEqual(res["latest_turn1"]["deferred_tools_total"], 4)

            unused_prefixes = [m["prefix"] for m in res["unused_mcp_connectors"]]
            self.assertEqual(unused_prefixes, ["idle_srv"])

            self.assertEqual(res["codex_remote_plugins"], [{"plugin": "google-drive", "skills": 1}])
            rec = res["recommendations"]
            self.assertIn("--disable-plugin vercel-plugin@mkt", rec["suggested_apply_cmd"])
            self.assertIn("--keep-plugin-in ~/my-next-app", rec["suggested_apply_cmd"])


if __name__ == "__main__":
    unittest.main()
