"""Small, independently constructed feeds; no network, fixture factory, or clock."""
import hashlib
import io
import json
import unittest
import warnings
import zipfile
from unittest.mock import patch

from holidaydesk.engine import audit, inspect_feed


CALH = "service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\n"
EXH = "service_id,date,exception_type\n"
TRIPH = "route_id,service_id,trip_id,direction_id\n"
STOPH = "trip_id,arrival_time,departure_time,stop_id,stop_sequence\n"
FREQH = "trip_id,start_time,end_time,headway_secs,exact_times\n"


def zipped(files):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as z:
        for name, contents in files.items():
            z.writestr(name, contents)
    return data.getvalue()


def basefiles():
    return {
        "routes.txt": "route_id,route_long_name\nR,Estuary service\nF,Ferry\n",
        "trips.txt": TRIPH+"R,WORK,tw,0\nR,REST,tr,0\nF,WORK,f1,1\n",
        "calendar.txt": CALH+"WORK,1,1,1,1,1,0,0,20260101,20260131\nREST,0,0,0,0,0,1,1,20260101,20260131\n",
        "calendar_dates.txt": EXH+"WORK,20260105,2\nREST,20260105,1\n",
        "stop_times.txt": STOPH+"tw,09:00:00,09:00:00,s,20\ntw,09:30:00,09:30:00,e,80\n"
                          "tr,25:34:00,25:34:00,e,9\ntr,25:10:00,25:10:00,s,3\n"
                          "f1,11:00:00,11:00:00,p,1\nf1,11:30:00,11:30:00,q,2\n",
    }


def input_zip(**files):
    data = basefiles()
    data.update(files)
    return zipped({k: v for k, v in data.items() if v is not None})


def notice(kind="suspended", **extra):
    return dict({"id": "circular 9", "date": "2026-01-05", "routes": ["R"],
                 "source": "Operator-supplied test circular, section 3.", "kind": kind}, **extra)


def one(feed=None, kind="suspended", **info):
    return audit(feed or input_zip(), [notice(kind, **info)])["rows"][0]


class ServiceCalendarTests(unittest.TestCase):
    def test_unmodified_input_and_stable_bound_fingerprints(self):
        f = input_zip()
        orig = hashlib.sha256(f).hexdigest()
        n = notice()
        text = json.dumps(n)
        output = audit(f, [n])
        self.assertEqual(json.dumps(n), text)
        self.assertEqual(hashlib.sha256(f).hexdigest(), orig)
        self.assertEqual(output["feed_sha256"], orig)
        key = output["rows"][0]["id"]
        self.assertEqual(one(f)["id"], key)
        canonical = json.dumps([orig, n, "R", "0"], sort_keys=True, separators=(",", ":"))
        self.assertEqual(hashlib.sha256(canonical.encode()).hexdigest(), key)
        self.assertNotEqual(one(f, source="revision")["id"], key)
        self.assertNotEqual(one(input_zip(**{"labels.txt": "different zip"}))["id"], key)

    def test_replacement_weekday_removed_and_weekend_added(self):
        row = one(kind="reference", reference_date="2026-01-04")
        self.assertEqual(row["status"], "match")
        actual = row["evidence"]["target"]
        self.assertEqual(actual["scheduled_count"], 1)
        svcs = {s["service_id"]: s for s in actual["calendar"]}
        self.assertEqual((svcs["WORK"]["weekly_active"], svcs["WORK"]["active"],
                          svcs["WORK"]["calendar_dates_line"]), (True, False, 2))
        self.assertEqual((svcs["REST"]["weekly_active"], svcs["REST"]["active"],
                          svcs["REST"]["calendar_dates_line"]), (False, True, 3))
        self.assertEqual(actual["first_departure"], "25:10:00")
        self.assertEqual(actual["trips"][0]["first_stop_times_line"], 5)
        self.assertEqual(actual["trips"][0]["last_stop_times_line"], 4)

    def test_missed_removal_is_visible_not_silently_inferred_from_holiday_name(self):
        f = input_zip(**{"calendar_dates.txt": EXH+"REST,20260105,1\n"})
        row = one(f, kind="reference", reference_date="2026-01-04")
        self.assertEqual(row["status"], "mismatch")
        self.assertEqual(row["evidence"]["comparison"]["extra_examples"][0]["departure"], "09:00:00")

    def test_service_day_not_civil_midnight(self):
        self.assertEqual(one(kind="window", start="24:00", end="25:10")["status"], "match")
        self.assertEqual(one(kind="window", start="00:00", end="01:10")["status"], "mismatch")
        self.assertEqual(one(kind="window", start="25:10", end="25:10")["status"], "match")
        with self.assertRaisesRegex(ValueError, "precedes"):
            one(kind="window", start="24:00", end="01:10")

    def test_dates_only_distinguishes_explicit_date_gap_and_out_of_bounds(self):
        f = input_zip(**{"calendar.txt": None, "calendar_dates.txt":
                         EXH+"REST,20260104,1\nWORK,20260108,1\n"})
        self.assertEqual(one(f, date="2026-01-04")["status"], "mismatch")
        self.assertEqual(one(f, date="2026-01-05")["status"], "insufficient")
        self.assertEqual(one(f, date="2026-01-09")["status"], "outside")
        self.assertEqual(one(f, kind="reference", date="2026-01-04",
                             reference_date="2026-02-01")["status"], "outside")

    def test_declared_range_can_assert_no_service_or_narrow_authority(self):
        files = {"calendar.txt": None, "calendar_dates.txt": EXH+"WORK,20260108,1\nREST,20260104,1\n",
                 "feed_info.txt": "feed_start_date,feed_end_date\n20260105,20260108\n"}
        f = input_zip(**files)
        self.assertEqual(one(f, date="2026-01-05")["status"], "match")
        self.assertEqual(one(f, date="2026-01-04")["status"], "outside")
        self.assertEqual(inspect_feed(f)["coverage"]["basis"], "feed_info.txt")

    def test_empty_or_unknown_route_not_proof_of_suspension(self):
        self.assertEqual(one(routes=["missing"])["status"], "insufficient")
        f = input_zip(**{"routes.txt": basefiles()["routes.txt"]+"E,Empty\n"})
        self.assertEqual(one(f, routes=["E"])["status"], "insufficient")
        rows = audit(f, [notice(routes=["*"])])["rows"]
        self.assertEqual({r["route_id"] for r in rows}, {"R", "F", "E"})

    def test_empty_reference_both_days_is_not_corroboration(self):
        self.assertEqual(one(kind="reference", routes=["F"], reference_date="2026-01-04")["status"], "insufficient")

    def test_missing_direction_cannot_imply_a_known_direction_is_suspended(self):
        f = input_zip(**{"trips.txt": basefiles()["trips.txt"].replace("REST,tr,0", "REST,tr,")})
        rows = {x["direction"]:x for x in audit(f, [notice()])["rows"]}
        self.assertEqual(rows["unknown"]["status"], "mismatch")
        self.assertEqual(rows["0"]["status"], "insufficient")
        rows = audit(f, [notice("reference", reference_date="2026-01-04")])["rows"]
        self.assertEqual({x["status"] for x in rows}, {"insufficient"})

    def test_no_templates_for_window_is_not_a_match(self):
        self.assertEqual(one(kind="window", routes=["F"], start="00:00", end="27:00")["status"], "mismatch")


class TimeEvidenceTests(unittest.TestCase):
    def test_exact_headway_does_not_count_template_or_exclusive_end(self):
        f = input_zip(**{"frequencies.txt": FREQH+"tr,12:00:00,13:00:00,900,1\n"})
        r = one(f, kind="window", start="12:00", end="12:45")
        self.assertEqual(r["status"], "match")
        t = r["evidence"]["target"]
        self.assertEqual((t["scheduled_count"], t["first_departure"], t["last_departure"]),
                         (4, "12:00:00", "12:45:00"))
        self.assertEqual(t["frequency_blocks"][0]["frequencies_line"], 2)
        self.assertEqual(one(f, kind="window", start="12:00", end="12:44:59")["status"], "mismatch")

    def test_approximate_frequency_never_fabricates_departures(self):
        f = input_zip(**{"frequencies.txt": FREQH+"tr,10:00:00,11:00:00,1100,\n"})
        r = one(f, kind="window", start="10:00", end="11:00")
        self.assertEqual(r["status"], "match")
        t = r["evidence"]["target"]
        self.assertEqual((t["scheduled_count"], t["first_departure"], t["last_departure"]),
                         (0, None, None))
        self.assertEqual(one(f, kind="window", start="10:02", end="10:40")["status"], "insufficient")
        self.assertEqual(one(f, kind="window", start="11:00", end="11:30")["status"], "mismatch")

    def test_changed_calling_pattern_with_same_first_and_last_times(self):
        f = basefiles()
        f["calendar_dates.txt"] = EXH+"WORK,20260105,2\nHOL,20260105,1\n"
        f["trips.txt"] += "R,HOL,holiday,0\n"
        f["stop_times.txt"] += ("holiday,25:10:00,25:10:00,s,3\n"
                                "holiday,25:34:00,25:34:00,other_platform,9\n")
        r = one(zipped(f), kind="reference", reference_date="2026-01-04")
        self.assertEqual(r["status"], "mismatch")
        self.assertEqual(r["evidence"]["comparison"]["missing_scheduled"], 1)
        self.assertEqual(r["evidence"]["comparison"]["extra_scheduled"], 1)

    def test_renamed_equivalent_trip_not_a_pattern_mismatch(self):
        f = basefiles()
        f["calendar_dates.txt"] = EXH+"WORK,20260105,2\nHOL,20260105,1\n"
        f["trips.txt"] += "R,HOL,holiday,0\n"
        f["stop_times.txt"] += ("holiday,25:10:00,25:10:00,s,1\n"
                                "holiday,25:34:00,25:34:00,e,2\n")
        self.assertEqual(one(zipped(f), kind="reference", reference_date="2026-01-04")["status"], "match")

    def test_incomplete_or_ambiguous_time_does_not_turn_into_zero(self):
        for stops in (None, STOPH, STOPH+"tr,12:00:00,,s,8\n",
                      STOPH+"tr,12:00:00,12:00:00,s,8\ntr,20:00:00,20:00:00,q,8\n",
                      STOPH+"tr,12:00:00,12:00:00,s,8\ntr,,,s,8\n"):
            with self.subTest(stops=stops):
                f = input_zip(**{"stop_times.txt": stops})
                self.assertEqual(one(f, kind="window", start="00:00", end="28:00")["status"], "insufficient")
                self.assertEqual(one(f, kind="reference", reference_date="2026-01-04")["status"], "insufficient")
                self.assertEqual(one(f)["status"], "mismatch")

    def test_missing_interior_times_limits_reference_not_origin_window(self):
        f = input_zip(**{"stop_times.txt": basefiles()["stop_times.txt"]+"tr,,,s2,4\n"})
        self.assertEqual(one(f, kind="reference", reference_date="2026-01-04")["status"], "insufficient")
        self.assertEqual(one(f, kind="window", start="25:00", end="26:00")["status"], "match")


class InputContractTests(unittest.TestCase):
    def test_corrupt_zip_and_invalid_or_duplicate_csv(self):
        with self.assertRaisesRegex(ValueError, "ZIP"):
            inspect_feed(b"not a zip")
        for name, bad in [
            ("calendar_dates.txt", EXH+"WORK,20260105,1\nWORK,20260105,2"),
            ("calendar_dates.txt", EXH+"WORK,20260230,2"),
            ("trips.txt", TRIPH+"R,WORK,x,0\nR,WORK,x,1"),
            ("trips.txt", TRIPH+"R,WORK,x,unknown"),
            ("trips.txt", TRIPH+"R,NOPE,x,0"),
            ("frequencies.txt", FREQH+"tr,10:00:00,11:00:00,0,1"),
            ("frequencies.txt", FREQH+"tr,10:00:00,11:00:00,500,1\ntr,10:30:00,11:15:00,500,1"),
            ("routes.txt", "route_id\nR,extra"),
            ("routes.txt", b"route_id\nR\xff"),
        ]:
            with self.subTest(name=name, bad=bad), self.assertRaises(ValueError):
                inspect_feed(input_zip(**{name:bad}))

    def test_duplicate_zip_members_and_member_limit(self):
        d = io.BytesIO()
        with warnings.catch_warnings(), zipfile.ZipFile(d, "w") as z:
            warnings.simplefilter("ignore", UserWarning)
            z.writestr("routes.txt","x")
            z.writestr("routes.txt","y")
        with self.assertRaisesRegex(ValueError,"duplicate"):
            inspect_feed(d.getvalue())
        with self.assertRaisesRegex(ValueError,"512"):
            inspect_feed(zipped({str(i):"" for i in range(513)}))

    def test_empty_optional_trailing_fields_in_historical_feeds(self):
        f = input_zip(**{"routes.txt":"route_id,route_short_name,route_long_name\nR\nF\n"})
        self.assertEqual(inspect_feed(f)["routes"][0], {"id":"F","name":"F"})

    def test_bad_notice_has_no_partial_audit(self):
        for bad in [{"kind":"reduced"}, {"date":"20260101"}, {"date":"2026-02-30"}, {"routes":[]},
                    {"routes":["R","*"]}, {"routes":["R","R"]}, {"source":" "},
                    {"kind":"reference", "reference_date":"2026-01-05"},
                    {"kind":"window", "start":"9:99","end":"24:00"},
                    {"direction":"1"}, {"kind":"suspended","start":"22:15"},
                    {"kind":["suspended"]}, {"routes":[{}]}, {"routes":["\ud800"]}]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                audit(input_zip(), [notice(id="valid"), notice(**bad)])
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            audit(input_zip(), [notice(),notice()])

    def test_aggregate_budget_limits_repeated_wildcard_evidence(self):
        notices = [notice(id="n"+str(i), routes=["*"]) for i in range(8)]
        f = input_zip()
        for cap, limit in [("MAX_EVIDENCE_BYTES", 8000), ("MAX_EVIDENCE_ITEMS", 22),
                           ("MAX_WORK_ITEMS", 13)]:
            with self.subTest(cap=cap), patch("holidaydesk.engine."+cap, limit):
                self.assertEqual(len(audit(f, notices[:1])["rows"]), 2)
                with self.assertRaisesRegex(ValueError, "split notices"):
                    audit(f, notices)

    def test_reference_expansion_has_separate_bound(self):
        f = input_zip(**{"frequencies.txt": FREQH+"tr,00:00:00,100:00:00,1,1\n"})
        self.assertEqual(one(f, kind="reference", reference_date="2026-01-04")["status"], "insufficient")
        # No expansion for a simple interval containment test.
        self.assertEqual(one(f, kind="window", start="0:00", end="99:59:59")["status"], "match")
