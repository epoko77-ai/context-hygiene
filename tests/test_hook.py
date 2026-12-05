import json
import os
import tempfile
import unittest
from pathlib import Path

from context_hygiene.hook import check_pretooluse, check_session_boundary, main_hook, run_hook_event


class TestHook(unittest.TestCase):
    def test_boundary_transcript_tail_fallback_and_dedup(self) -> None:
        sid = f"unit_hook_{os.getpid()}"
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            tp = home / "transcript.jsonl"
            tp.write_text(
                json.dumps(
                    {
                        "message": {
                            "model": "claude-opus-5-5",
                            "usage": {
                                "input_tokens": 5,
                                "cache_creation_input_tokens": 0,
                                "cache_read_input_tokens": 360000,
                            },
                        }
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            # Clean any leftover state files
            for suf in ("calls", "warned_long", "reads"):
                f = Path(tempfile.gettempdir()) / f"ctxhygiene_{sid}_{suf}"
                if f.exists():
                    f.unlink()

            fired_first = check_session_boundary(
                {"session_id": sid, "transcript_path": str(tp)},
                home=home,
                increment_call=True,
                lang="en",
            )
            fired_second = check_session_boundary(
                {"session_id": sid, "transcript_path": str(tp)},
                home=home,
                increment_call=True,
                lang="ko",
            )
            self.assertTrue(fired_first)
            self.assertFalse(fired_second)

            for suf in ("calls", "warned_long", "reads"):
                f = Path(tempfile.gettempdir()) / f"ctxhygiene_{sid}_{suf}"
                if f.exists():
                    f.unlink()

    def test_pretooluse_and_exit_zero(self) -> None:
        sid = f"unit_pre_{os.getpid()}"
        self.assertTrue(check_pretooluse({"session_id": sid, "tool_name": "Bash", "tool_input": {"command": "pytest"}}))
        self.assertFalse(check_pretooluse({"session_id": sid, "tool_name": "Bash", "tool_input": {"command": "pytest > /tmp/t.log"}}))
        self.assertEqual(run_hook_event("posttooluse", {}), 0)
        self.assertEqual(main_hook(["self-test"]), 0)


if __name__ == "__main__":
    unittest.main()
