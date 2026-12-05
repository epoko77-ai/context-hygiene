import datetime
import json
import tempfile
import unittest
from pathlib import Path

from context_hygiene.audit import audit_agy, audit_claude, audit_codex, run_audit


class TestAudit(unittest.TestCase):
    def setUp(self) -> None:
        self.tz = datetime.timezone.utc
        self.cutoff = datetime.datetime(2026, 11, 1, 0, 0, tzinfo=self.tz)

    def test_claude_dedup_synthetic_and_cutoff(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            pdir = home / ".claude" / "projects" / "demo-proj"
            pdir.mkdir(parents=True)
            rows = [
                # Before cutoff -> ignored
                {
                    "timestamp": "2026-10-31T23:59:00Z",
                    "requestId": "req_old",
                    "message": {
                        "id": "msg_old",
                        "model": "claude-opus-5-5",
                        "usage": {"input_tokens": 100, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 500, "output_tokens": 50},
                    },
                },
                # Streaming duplicate: lower output_tokens then final higher output_tokens
                {
                    "timestamp": "2026-11-02T01:00:00Z",
                    "requestId": "req_1",
                    "message": {
                        "id": "msg_1",
                        "model": "claude-opus-5-5",
                        "usage": {"input_tokens": 10, "cache_creation_input_tokens": 1000, "cache_read_input_tokens": 20000, "output_tokens": 5},
                    },
                },
                {
                    "timestamp": "2026-11-02T01:00:02Z",
                    "requestId": "req_1",
                    "message": {
                        "id": "msg_1",
                        "model": "claude-opus-5-5",
                        "usage": {"input_tokens": 10, "cache_creation_input_tokens": 1000, "cache_read_input_tokens": 20000, "output_tokens": 200},
                    },
                },
                # Synthetic -> ignored
                {
                    "timestamp": "2026-11-02T01:01:00Z",
                    "requestId": "req_syn",
                    "message": {
                        "id": "msg_syn",
                        "model": "<synthetic>",
                        "usage": {"input_tokens": 999, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0, "output_tokens": 999},
                    },
                },
            ]
            (pdir / "sess1.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")

            res = audit_claude(home, self.cutoff)
            self.assertTrue(res["available"])
            self.assertEqual(res["sessions"], 1)
            self.assertEqual(res["calls"], 1)
            self.assertEqual(res["input_uncached"], 10)
            self.assertEqual(res["cache_create"], 1000)
            self.assertEqual(res["cache_read"], 20000)
            self.assertEqual(res["output"], 200)
            self.assertEqual(res["turn1_median"], 21010)

    def test_codex_delta_and_counter_reset(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            sdir = home / ".codex" / "sessions" / "2026" / "11" / "05"
            sdir.mkdir(parents=True)
            events = [
                {"timestamp": "2026-11-05T00:00:00Z", "type": "turn_context", "payload": {"model": "gpt-6.2-astra"}},
                {
                    "timestamp": "2026-11-05T00:00:05Z",
                    "type": "event_msg",
                    "payload": {
                        "type": "token_count",
                        "info": {"total_token_usage": {"input_tokens": 1000, "cached_input_tokens": 600, "output_tokens": 100, "reasoning_output_tokens": 20, "total_tokens": 1100}},
                    },
                },
                {
                    "timestamp": "2026-11-05T00:00:10Z",
                    "type": "event_msg",
                    "payload": {
                        "type": "token_count",
                        "info": {"total_token_usage": {"input_tokens": 2500, "cached_input_tokens": 1800, "output_tokens": 250, "reasoning_output_tokens": 50, "total_tokens": 2750}},
                    },
                },
                # Counter reset (< prev total 2750)
                {
                    "timestamp": "2026-11-05T00:01:00Z",
                    "type": "event_msg",
                    "payload": {
                        "type": "token_count",
                        "info": {"total_token_usage": {"input_tokens": 500, "cached_input_tokens": 200, "output_tokens": 50, "reasoning_output_tokens": 10, "total_tokens": 550}},
                    },
                },
            ]
            (sdir / "rollout.jsonl").write_text("\n".join(json.dumps(e) for e in events) + "\n", encoding="utf-8")

            res = audit_codex(home, self.cutoff)
            self.assertTrue(res["available"])
            self.assertEqual(res["sessions"], 1)
            self.assertEqual(res["calls"], 3)
            self.assertEqual(res["total_tokens"], 3300)
            self.assertEqual(res["cache_read"], 2000)
            self.assertEqual(res["input_uncached"], 1000)
            self.assertEqual(res["output"], 300)

    def test_agy_planner_and_checkpoint(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            logs = home / ".gemini" / "antigravity-cli" / "brain" / "conv1" / ".system_generated" / "logs"
            logs.mkdir(parents=True)
            rows = [
                {
                    "type": "PLANNER_RESPONSE",
                    "model": "gemini-4-neon-high",
                    "created_at": "2026-11-20T10:00:00Z",
                    "input_tokens": 1000,
                    "cache_read_tokens": 5000,
                    "output_tokens": 200,
                },
                {
                    "type": "CHECKPOINT",
                    "created_at": "2026-11-20T10:05:00Z",
                    "input_tokens": 500,
                    "cache_read_tokens": 3000,
                    "output_tokens": 100,
                },
            ]
            (logs / "transcript.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")

            res = audit_agy(home, self.cutoff)
            self.assertTrue(res["available"])
            self.assertEqual(res["total_tokens"], 9800)
            self.assertEqual(res["cache_read"], 8000)
            self.assertEqual(res["output"], 300)

            combined = run_audit(home, self.cutoff)
            self.assertEqual(combined["grand_total"], 9800)


if __name__ == "__main__":
    unittest.main()
