import contextlib
import datetime
import io
import json
import tempfile
import unittest
from pathlib import Path

from context_hygiene.audit import run_audit
from context_hygiene.cli import main
from context_hygiene.report import format_scorecard, render_bar
from context_hygiene.xray import run_xray


class TestReportAndScan(unittest.TestCase):
    def test_render_bar_clamping(self) -> None:
        self.assertEqual(render_bar(-10.0, width=10), "░" * 10)
        self.assertEqual(render_bar(0.0, width=10), "░" * 10)
        self.assertEqual(render_bar(50.0, width=10), "█" * 5 + "░" * 5)
        self.assertEqual(render_bar(150.0, width=10), "█" * 10)

    def test_scorecard_empty_home_safe(self) -> None:
        cutoff = datetime.datetime(2026, 11, 1, 0, 0, tzinfo=datetime.timezone.utc)
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            aud = run_audit(home, cutoff)
            xr = run_xray(home, cutoff)
            card = format_scorecard(aud, xr)
            self.assertIn("CONTEXT HYGIENE SCAN", card)
            self.assertIn("EST. CONSERVATIVE SAVINGS", card)
            self.assertIn("context-hygiene rollback latest", card)

    def test_cli_scan_json(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = main(["scan", "--days", "7", "--json", "--home", td])
            self.assertEqual(rc, 0)
            payload = json.loads(buf.getvalue())
            self.assertIn("audit", payload)
            self.assertIn("xray", payload)


if __name__ == "__main__":
    unittest.main()
