"""Golden audit exercises and an opt-in real-operator check. No network calls."""
import hashlib
import json
import os
from pathlib import Path
from unittest import TestCase, skipUnless

from holidaydesk.data.build_fixtures import build
from holidaydesk.engine import audit

HERE = Path(__file__).resolve().parents[1] / "holidaydesk" / "data"
UP_SHA = "601c23ab7fb80d54f9e5776eb5f73283fee61d6db41338fede906cadd9680ae9"


def exercise(feed, notices):
    return audit((HERE / feed).read_bytes(), json.loads((HERE / notices).read_bytes()))["rows"]


class ExampleReceipts(TestCase):
    def test_original_archives_are_reproducible(self):
        self.assertEqual(build(), (HERE / "demo.zip").read_bytes())
        self.assertEqual(build(True), (HERE / "dates-only.zip").read_bytes())

    def test_winter_circular(self):
        findings = exercise("demo.zip", "demo-notices.json")
        self.assertCountEqual([(r["notice_id"], r["route_id"], r["direction"], r["status"]) for r in findings],
                              [("WIN-01", "H1", d, "mismatch") for d in "01"] +
                              [("WIN-02", "A2", d, "match") for d in "01"] +
                              [("WIN-03", "N7", "0", "match"), ("WIN-04", "Q4", "unknown", "insufficient")] +
                              [("WIN-05", "H1", d, "outside") for d in "01"])
        example = {r["notice_id"]: r["evidence"] for r in findings}
        self.assertEqual(example["WIN-03"]["target"]["first_departure"], "25:10:00")
        self.assertEqual(example["WIN-02"]["reference"]["date"], "2026-12-20")
        self.assertEqual({s["exception_type"] for s in example["WIN-02"]["target"]["calendar"]}, {1, 2})
        self.assertTrue(example["WIN-04"]["target"]["frequency_blocks"])

    def test_dates_only(self):
        self.assertCountEqual([(r["notice_id"], r["direction"], r["status"])
                               for r in exercise("dates-only.zip", "dates-only-notices.json")],
                              [(i, d, s) for i, s in [("ROSTER-01", "match"), ("ROSTER-02", "match"),
                                                      ("ROSTER-03", "mismatch")] for d in "01"])

    def test_official_standard_example(self):
        self.assertEqual(hashlib.sha256((HERE / "standard-sample.zip").read_bytes()).hexdigest(),
                         "46404f91b8f852bf1037f7901abc215d91d1bbe2a4362c5b02a3f9ced53c8d65")
        self.assertCountEqual([(r["notice_id"], r["status"]) for r in
                               exercise("standard-sample.zip", "standard-notices.json")],
                              [("SPEC-01", "match")] * 2 + [("SPEC-02", "mismatch")] * 2)

    @skipUnless(os.environ.get("HOLIDAYDESK_UP_EXPRESS_ZIP"), "Set HOLIDAYDESK_UP_EXPRESS_ZIP for the pinned external feed")
    def test_local_operator_snapshot(self):
        path = Path(os.environ["HOLIDAYDESK_UP_EXPRESS_ZIP"])
        feed = path.read_bytes()
        self.assertEqual(hashlib.sha256(feed).hexdigest(), UP_SHA,
                         "Producer URLs rotate: this receipt applies only to the specified snapshot.")
        notices = [{"id":"FILE-TEST","date":"2026-11-18","routes":["UP"],"kind":"suspended",
                    "source":"Synthetic QA control; not an agency announcement"}]
        r = audit(feed, notices)
        self.assertEqual(r["coverage"]["start"], "2026-11-17")
        self.assertEqual(r["coverage"]["end"], "2027-05-16")
        self.assertCountEqual([(x["direction"], x["status"], x["evidence"]["target"]["scheduled_count"]) for x in r["rows"]],
                              [("0", "mismatch", 81), ("1", "mismatch", 79)])
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), UP_SHA)
