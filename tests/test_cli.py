"""Exercise the CLI as a subprocess, including report bytes and exit statuses."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "holidaydesk" / "data"
DEMO_SUMMARY = b"Summary: 8 rows; match=3; mismatch=2; insufficient=1; outside=2\n"


def audit_cli(*args, notices=None):
    return subprocess.run(
        [sys.executable, "-m", "holidaydesk", "audit", str(DATA / "demo.zip"),
         str(notices or DATA / "demo-notices.json"), *map(str, args)],
        cwd=ROOT, capture_output=True, timeout=30,
    )


class AuditSummaryTests(unittest.TestCase):
    def test_summary_leaves_each_stdout_report_unchanged(self):
        for fmt in ("json", "csv", "html"):
            with self.subTest(format=fmt):
                original = audit_cli("--format", fmt)
                summarized = audit_cli("--format", fmt, "--summary")
                self.assertEqual(original.returncode, 0, original.stderr)
                self.assertEqual(summarized.returncode, 0, summarized.stderr)
                self.assertEqual(original.stderr, b"")
                self.assertEqual(summarized.stdout, original.stdout)
                self.assertEqual(summarized.stderr.splitlines(), DEMO_SUMMARY.splitlines())

    def test_summary_and_findings_exit_after_complete_file_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "report.json"
            completed = audit_cli("--out", output, "--summary", "--fail-on-findings")
            self.assertEqual(completed.returncode, 3, completed.stderr)
            self.assertEqual(completed.stdout, b"")
            self.assertEqual(len(json.loads(output.read_bytes())["rows"]), 8)
            messages = completed.stderr.decode().splitlines()
            self.assertEqual(messages, [f"8 rows -> {output}", DEMO_SUMMARY.decode().strip()])

    def test_zero_counts_and_matching_audit_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            notices = Path(tmp) / "matching.json"
            source = json.loads((DATA / "demo-notices.json").read_bytes())
            notices.write_text(json.dumps([n for n in source if n["id"] == "WIN-02"]),
                               encoding="utf-8")
            completed = audit_cli("--summary", "--fail-on-findings", notices=notices)
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertEqual(len(json.loads(completed.stdout)["rows"]), 2)
            self.assertEqual(completed.stderr.decode().splitlines(),
                             ["Summary: 2 rows; match=2; mismatch=0; insufficient=0; outside=0"])

    def test_failed_exports_do_not_print_a_success_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "existing.json"
            output.write_bytes(b"keep this report")
            completed = audit_cli("--out", output, "--summary")
            self.assertEqual(completed.returncode, 2)
            self.assertEqual(completed.stdout, b"")
            self.assertNotIn(b"Summary:", completed.stderr)
            self.assertEqual(output.read_bytes(), b"keep this report")
            invalid = Path(tmp) / "invalid.json"
            invalid.write_text("[]", encoding="utf-8")
            failed = audit_cli("--summary", notices=invalid)
            self.assertEqual(failed.returncode, 2)
            self.assertEqual(failed.stdout, b"")
            self.assertNotIn(b"Summary:", failed.stderr)
