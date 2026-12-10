"""Regression feeds are constructed in memory and never fetch external data."""
import io
import unittest
import zipfile

from holidaydesk.engine import audit, inspect_feed


def feed_with_incomplete_times(trip_id, departure="25:10:00"):
    files = {
        "routes.txt": "route_id\nR\n",
        "trips.txt": f"route_id,service_id,trip_id,direction_id\nR,DAILY,{trip_id},0\n",
        "calendar.txt": (
            "service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\n"
            "DAILY,1,1,1,1,1,1,1,20261201,20261231\n"
        ),
        "stop_times.txt": (
            "trip_id,arrival_time,departure_time,stop_id,stop_sequence\n"
            f"{trip_id},25:10:00,{departure},origin,1\n"
            f"{trip_id},,,intermediate,2\n"
            f"{trip_id},25:40:00,25:40:00,terminus,3\n"
        ),
    }
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return data.getvalue()


def window_notice():
    return {
        "id": "LATE-01", "date": "2026-12-25", "source": "Synthetic holiday bulletin",
        "routes": ["R"], "kind": "window", "start": "25:00", "end": "26:00",
    }


class OriginWindowRegressions(unittest.TestCase):
    def test_trip_id_cannot_change_origin_evidence_interpretation(self):
        for trip_id in ("ordinary-trip", "first-stop-express"):
            with self.subTest(trip_id=trip_id):
                row = audit(feed_with_incomplete_times(trip_id), [window_notice()])["rows"][0]
                self.assertEqual(row["status"], "match")
                self.assertEqual(row["evidence"]["target"]["first_departure"], "25:10:00")
                self.assertTrue(row["evidence"]["target"]["issues"])

    def test_missing_origin_departure_remains_insufficient(self):
        row = audit(feed_with_incomplete_times("first-stop-express", ""),
                    [window_notice()])["rows"][0]
        self.assertEqual(row["status"], "insufficient")
        self.assertIsNone(row["evidence"]["target"]["trips"][0]["departure"])

    def test_incomplete_interior_times_still_prevent_reference_match(self):
        notice = window_notice()
        del notice["start"], notice["end"]
        notice.update(kind="reference", reference_date="2026-12-20")
        row = audit(feed_with_incomplete_times("first-stop-express"), [notice])["rows"][0]
        self.assertEqual(row["status"], "insufficient")


class ArchiveErrorRegressions(unittest.TestCase):
    @unittest.skipIf(zipfile.bz2 is None, "Python build does not support BZIP2 ZIP members")
    def test_corrupt_bzip2_member_is_a_public_input_error(self):
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w", zipfile.ZIP_BZIP2) as archive:
            archive.writestr("routes.txt", "route_id\nR\n")
            member = archive.getinfo("routes.txt")
        damaged = bytearray(data.getvalue())
        # This test archive has no extra fields; destroy the BZIP2 stream header
        # while leaving ZIP metadata intact so decompression raises OSError.
        payload = member.header_offset + 30 + len(member.filename.encode("utf-8"))
        damaged[payload:payload + 3] = b"BAD"
        for reader in (inspect_feed, lambda blob: audit(blob, [window_notice()])):
            with self.subTest(reader=reader), self.assertRaisesRegex(ValueError, "Could not read GTFS ZIP"):
                reader(bytes(damaged))
