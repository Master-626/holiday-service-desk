"""Build the two original, fictional GTFS ZIPs. No downloads; identical on every OS.

Run as a script to replace ONLY the two generated sample files next to this file.
"""
import csv
import io
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def table(headers, *rows):
    out = io.StringIO(newline="")
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(headers.split(","))
    writer.writerows(rows)
    return out.getvalue().encode("utf-8")


def archive(files):
    out = io.BytesIO()
    # No DEFLATE version variability. Fixed names, order, times and permissions.
    with zipfile.ZipFile(out, "w") as z:
        for name, data in sorted(files.items()):
            info = zipfile.ZipInfo(name + ".txt", (2020, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, data)
    return out.getvalue()


def clock(total_minutes):
    return f"{total_minutes // 60:02}:{total_minutes % 60:02}:00"


def build(exceptions_only=False):
    routes = [("H1", "Harbor Link"), ("A2", "Archive Line"), ("N7", "Night Pier"), ("Q4", "Quarry Loop")]
    if exceptions_only:
        routes = routes[:2]
    stops = [("H", "Harbor Gate", 42.3100, -71.0450),
             ("A", "Archive Steps", 42.3160, -71.0520),
             ("N", "North Pier", 42.3120, -71.0330),
             ("Q", "Quarry Court", 42.3050, -71.0470)]
    # First stop, last stop, first-stop departure minutes; times keep the GTFS day.
    planned = [
        ("H1", "H-WD", "harbor-0705", "0", "H", "A", 425),
        ("H1", "H-WD", "harbor-1740", "1", "A", "H", 1060),
        ("A2", "A-WD", "archive-0645", "0", "A", "H", 405),
        ("A2", "A-WD", "archive-1720", "1", "H", "A", 1040),
        ("A2", "A-SUN", "archive-1015", "0", "A", "H", 615),
        ("A2", "A-SUN", "archive-1430", "1", "H", "A", 870),
        ("N7", "N-ALL", "pier-2510", "0", "N", "H", 1510),
        ("Q4", "Q-ALL", "quarry-loop-template", "", "Q", "A", 1080),
    ]
    if exceptions_only:
        planned = [t for t in planned if t[1] in {"H-WD", "A-SUN"}]
    tables = {
        "agency": table("agency_id,agency_name,agency_url,agency_timezone",
                        ("WT", "Wickwater Transit (fictional)", "https://example.invalid/wickwater", "America/New_York")),
        "feed_info": table("feed_publisher_name,feed_publisher_url,feed_lang,feed_start_date,feed_end_date,feed_version",
                           ("Wickwater teaching desk", "https://example.invalid/wickwater", "en", "20261201", "20261231", "winter-case-1")),
        "routes": table("route_id,agency_id,route_short_name,route_long_name,route_type",
                        *((r, "WT", r, name, 3) for r, name in routes)),
        "stops": table("stop_id,stop_name,stop_lat,stop_lon", *stops),
        "trips": table("route_id,service_id,trip_id,direction_id", *(t[:4] for t in planned)),
        "stop_times": table("trip_id,arrival_time,departure_time,stop_id,stop_sequence",
                            *[(tid, clock(m + seq * 14), clock(m + seq * 14), stop, seq + 1)
                              for _, _, tid, _, first, last, m in planned for seq, stop in enumerate((first, last))]),
    }
    if exceptions_only:
        tables["calendar_dates"] = table("service_id,date,exception_type",
                                         ("H-WD", "20261223", 1), ("A-SUN", "20261225", 1),
                                         ("H-WD", "20261229", 1))
    else:
        tables["calendar"] = table("service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date",
                                   *((sid, *map(int, flags), "20261201", "20261231") for sid, flags in
                                     (("H-WD", "1111100"), ("A-WD", "1111100"), ("A-SUN", "0000001"),
                                      ("N-ALL", "1111111"), ("Q-ALL", "1111111"))))
        tables["calendar_dates"] = table("service_id,date,exception_type", ("A-WD", "20261225", 2),
                                         ("A-SUN", "20261225", 1), ("H-WD", "20261224", 2))
        tables["frequencies"] = table("trip_id,start_time,end_time,headway_secs,exact_times",
                                      ("quarry-loop-template", "18:00:00", "21:00:00", 900, 0))
    return archive(tables)


if __name__ == "__main__":
    for filename, exceptions_only in [("demo.zip", False), ("dates-only.zip", True)]:
        (HERE / filename).write_bytes(build(exceptions_only))
