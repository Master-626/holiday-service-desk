import csv
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from holidaydesk.reporting import dossier, export


ROOT = Path(__file__).resolve().parents[1]
FEED = ROOT / "holidaydesk" / "data" / "demo.zip"


class NoticeIdentityExports(unittest.TestCase):
    def setUp(self):
        self.notices = [
            {
                "id": notice_id,
                "date": "2026-12-25",
                "routes": ["H1"],
                "kind": "suspended",
                "source": source,
            }
            for notice_id, source in (
                ("ID", "First circular"),
                (" ID ", "Separate circular with a distinct notice ID"),
            )
        ]

    def assert_notice_associations(self, payload):
        rows = list(csv.DictReader(io.StringIO(payload.decode("utf-8-sig"))))
        self.assertEqual(len(rows), 4)
        notices = {notice["id"]: notice for notice in self.notices}
        self.assertEqual({row["notice_id"] for row in rows}, set(notices))
        for row in rows:
            notice = notices[row["notice_id"]]
            self.assertEqual(row["source"], notice["source"])
            self.assertEqual(json.loads(row["notice_json"]), notice)
            self.assertEqual(json.loads(row["evidence_json"])["notice"]["id"], notice["id"])

    def test_csv_preserves_exact_notice_ids_and_source_associations(self):
        audit = dossier(FEED.read_bytes(), self.notices)
        self.assert_notice_associations(export(audit, {}, "csv"))

    def test_cli_csv_accepts_distinct_whitespace_notice_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            notices_path = Path(tmp) / "notices.json"
            notices_path.write_text(json.dumps(self.notices), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-m", "holidaydesk", "audit", str(FEED),
                 str(notices_path), "--format", "csv"],
                cwd=ROOT,
                capture_output=True,
                check=False,
            )
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8"))
        self.assert_notice_associations(result.stdout)
