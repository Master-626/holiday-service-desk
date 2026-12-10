"""Read-only holiday-notice reconciliation, using local GTFS service-day time.

Public API: inspect_feed(zip_bytes), audit(zip_bytes, notices). Both return
JSON-ready values. Invalid inputs raise ValueError; unknown evidence is not zero.
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import json
import re
import zipfile
import zlib
from bisect import bisect_right
from collections import Counter, defaultdict
from contextlib import contextmanager

WEEK = "monday tuesday wednesday thursday friday saturday sunday".split()
MIB = 1024 * 1024
MAX_ZIP = 48 * MIB
MAX_INFLATED = 128 * MIB
MAX_EVENTS = 200_000  # reference-day expansion; window checks use arithmetic
MAX_EVIDENCE_ITEMS = 125_000
MAX_EVIDENCE_BYTES = 32 * MIB
MAX_WORK_ITEMS = 3_000_000
CLOCK = re.compile(r"([0-9]{1,3}):([0-5][0-9]):([0-5][0-9])\Z")
UNKNOWN = "unknown"


def _canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"))


def _digest(value):
    return hashlib.sha256(_canonical(value).encode()).hexdigest()


class _Budget:
    """Bound cumulative work AND repeated evidence, not just the ZIP size."""
    def __init__(self):
        self.count = MAX_EVIDENCE_ITEMS
        self.size = MAX_EVIDENCE_BYTES
        self.work = MAX_WORK_ITEMS

    def spend(self, *, items=0, size=0, work=0):
        self.count -= items
        self.size -= size
        self.work -= work
        if min(self.count, self.size, self.work) < 0:
            raise ValueError("Audit evidence/work budget exceeded: split notices by date or route and retry")

    def record(self, item):
        self.spend(items=1, size=len(_canonical(item))+2)
        return item


def _clock(value, short=False):
    if short and isinstance(value, str) and value.count(":") == 1:
        value += ":00"
    m = CLOCK.fullmatch(value or "")
    if m:
        h, m, s = map(int, m.groups())
        return h * 3600 + m * 60 + s
    return None


def _fmt(s):
    return None if s is None else f"{s//3600:02d}:{s//60%60:02d}:{s%60:02d}"


def _date(value, name, gtfs=False):
    try:
        if gtfs and isinstance(value, str) and re.fullmatch(r"[0-9]{8}", value):
            return dt.date(int(value[:4]), int(value[4:6]), int(value[6:]))
        if not gtfs and isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            return dt.date.fromisoformat(value)
    except ValueError:
        pass
    raise ValueError(f"{name}: expected a valid {'YYYYMMDD' if gtfs else 'YYYY-MM-DD'} date")


@contextmanager
def _archive(blob):
    if not isinstance(blob, bytes) or len(blob) > MAX_ZIP:
        raise ValueError("Expected GTFS ZIP bytes (maximum 48 MiB compressed)")
    try:
        with zipfile.ZipFile(io.BytesIO(blob)) as archive:
            entries = archive.infolist()
            names = [i.filename for i in entries]
            if len(entries) > 512 or sum(i.file_size for i in entries) > MAX_INFLATED:
                raise ValueError("GTFS ZIP exceeds 512 members or 128 MiB expanded")
            if len(set(names)) != len(names):
                raise ValueError("GTFS ZIP has duplicate member names")
            if any(i.flag_bits & 1 for i in entries):
                raise ValueError("Encrypted GTFS ZIP members are not supported")
            yield archive
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError, UnicodeError, OSError,
            csv.Error, EOFError, zlib.error) as exc:
        raise ValueError(f"Could not read GTFS ZIP / UTF-8 CSV: {exc}") from exc


def _rows(z, file, cols, required=False):
    """Stream physical CSV line references. No ZIP contents are extracted."""
    if file not in z.namelist():
        if required:
            raise ValueError(f"Missing {file} at ZIP root")
        return
    with z.open(file) as raw, io.TextIOWrapper(raw, encoding="utf-8-sig", newline="") as f:
        # Historical GTFS examples omit delimiters for trailing empty optional
        # columns. Treat them as empty, never shift or invent required values.
        reader = csv.DictReader(f, strict=True, restval="")
        headers = reader.fieldnames or []
        if len(headers) != len(set(headers)) or not set(cols).issubset(headers):
            raise ValueError(f"{file}: missing required or duplicate columns; need {', '.join(cols)}")
        for record_no, row in enumerate(reader, 1):
            line = reader.line_num
            if record_no > 600_000:
                raise ValueError(f"{file}: limit of 600000 records exceeded")
            if None in row:
                raise ValueError(f"{file}:{line}: wrong number of CSV fields")
            if any(not row[k].strip() for k in cols):
                raise ValueError(f"{file}:{line}: empty required value ({', '.join(cols)})")
            yield line, row


class _Feed:
    def __init__(self, z, sha):
        self.sha = sha
        self.names = {}
        self.cal = {}
        self.exceptions = defaultdict(dict)
        self.exception_days = set()
        self.trips = {}
        self.by_route = defaultdict(lambda: defaultdict(list))
        self.blocks = defaultdict(list)
        self.stops = defaultdict(list)
        self.profile_cache = {}
        self.ranges = set()
        for line, r in _rows(z, "routes.txt", ["route_id"], True):
            key = r["route_id"]
            if key in self.names:
                raise ValueError(f"routes.txt:{line}: duplicate route_id {key}")
            self.names[key] = r.get("route_long_name") or r.get("route_short_name") or key
        if not self.names:
            raise ValueError("routes.txt: no routes found")
        bounds = []
        for line, r in _rows(z, "calendar.txt", ["service_id", "start_date", "end_date", *WEEK]):
            a, b = (_date(r[k], f"calendar.txt:{line}", True) for k in ("start_date", "end_date"))
            if r["service_id"] in self.cal or a > b or any(r[d] not in ("0", "1") for d in WEEK):
                raise ValueError(f"calendar.txt:{line}: duplicate service, reversed range, or invalid weekday")
            self.cal[r["service_id"]] = (a, b, tuple(r[d] == "1" for d in WEEK), line)
            self.ranges.add((a, b))
            bounds.extend((a, b))
        for line, r in _rows(z, "calendar_dates.txt", ["service_id", "date", "exception_type"]):
            day = _date(r["date"], f"calendar_dates.txt:{line}", True)
            ex = self.exceptions[r["service_id"]]
            if day in ex or r["exception_type"] not in ("1", "2"):
                raise ValueError(f"calendar_dates.txt:{line}: duplicate exception or invalid exception_type")
            ex[day] = (int(r["exception_type"]), line)
            self.exception_days.add(day)
            bounds.append(day)
        if not bounds:
            raise ValueError("No service calendar: supply calendar.txt or calendar_dates.txt with dates")
        self.start, self.end = min(bounds), max(bounds)
        merged = []
        for a, b in sorted(self.ranges):
            if merged and a <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(b, merged[-1][1]))
            else:
                merged.append((a, b))
        self.range_starts = [a for a, _ in merged]
        self.range_ends = [b for _, b in merged]
        del self.ranges
        self.declared_line = None
        for count, (line, r) in enumerate(_rows(z, "feed_info.txt", []), 1):
            if count > 1:
                raise ValueError("feed_info.txt: multiple dataset ranges are ambiguous")
            a, b = r.get("feed_start_date"), r.get("feed_end_date")
            if bool(a) != bool(b):
                raise ValueError("feed_info.txt: provide both feed_start_date and feed_end_date, or neither")
            if a:
                self.start, self.end = _date(a, "feed_start_date", True), _date(b, "feed_end_date", True)
                self.declared_line = line
                if self.start > self.end:
                    raise ValueError("feed_info.txt: reversed coverage interval")
        for line, r in _rows(z, "trips.txt", ["trip_id", "route_id", "service_id"], True):
            t, route, svc = (r[k] for k in ("trip_id", "route_id", "service_id"))
            raw_direction = r.get("direction_id") or ""
            d = raw_direction or UNKNOWN
            if t in self.trips or route not in self.names or raw_direction not in ("0", "1", ""):
                raise ValueError(f"trips.txt:{line}: duplicate trip, unknown route, or invalid direction")
            if svc not in self.cal and svc not in self.exceptions:
                raise ValueError(f"trips.txt:{line}: service_id {svc!r} not found in calendar tables")
            self.trips[t] = (svc, line)
            self.by_route[route][d].append(t)
        for line, r in _rows(z, "stop_times.txt", ["trip_id", "stop_sequence"]):
            t = r["trip_id"]
            if t not in self.trips or not re.fullmatch("[0-9]{1,12}", r["stop_sequence"]):
                raise ValueError(f"stop_times.txt:{line}: unknown trip or invalid stop_sequence")
            point = r.get("stop_id") or ""
            arr, dep = r.get("arrival_time") or "", r.get("departure_time") or ""
            flex = bool(r.get("start_pickup_drop_off_window") or r.get("end_pickup_drop_off_window"))
            self.stops[t].append((int(r["stop_sequence"]), point, _clock(arr), _clock(dep), line, flex))
        for line, r in _rows(z, "frequencies.txt", ["trip_id", "start_time", "end_time", "headway_secs"]):
            t = r["trip_id"]
            a, b = _clock(r["start_time"]), _clock(r["end_time"])
            step, exact = r["headway_secs"], r.get("exact_times") or "0"
            if (t not in self.trips or a is None or b is None or a >= b or exact not in ("0", "1")
                    or not re.fullmatch(r"[0-9]{1,9}", step) or int(step) <= 0):
                raise ValueError(f"frequencies.txt:{line}: invalid trip, interval, exact_times, or headway_secs")
            self.blocks[t].append((a, b, int(step), exact == "1", line))
        for t, blocks in self.blocks.items():
            blocks.sort()
            if any(y[0] < x[1] for x, y in zip(blocks, blocks[1:])):
                raise ValueError(f"frequencies.txt: overlapping blocks for {t}")

    def metadata(self):
        return {
            "feed_sha256": self.sha,
            "routes": [{"id": k, "name": self.names[k]} for k in sorted(self.names)],
            "coverage": {"start": self.start.isoformat(), "end": self.end.isoformat(),
                         "basis": "feed_info.txt" if self.declared_line else "calendar evidence",
                         "feed_info_line": self.declared_line},
        }

    def coverage(self, day):
        if day < self.start or day > self.end:
            return "outside"
        ix = bisect_right(self.range_starts, day) - 1
        if self.declared_line or day in self.exception_days or (ix >= 0 and day <= self.range_ends[ix]):
            return "covered"
        return "gap"

    def service(self, svc, day):
        base = self.cal.get(svc)
        ex = self.exceptions.get(svc, {}).get(day)
        base_active = bool(base and base[0] <= day <= base[1] and base[2][day.weekday()])
        return {
            "service_id": svc, "active": ex[0] == 1 if ex else base_active,
            "weekly_active": base_active,
            "calendar_line": base[3] if base else None,
            "exception_type": ex[0] if ex else None,
            "calendar_dates_line": ex[1] if ex else None,
            "resolution": ("added" if ex[0] == 1 else "removed") if ex else
                          ("weekly rule" if base else "no exception on this date"),
        }

    def profile(self, t):
        if t in self.profile_cache:
            return self.profile_cache[t]
        # Consume raw rows once; the compact signature and evidence are cached.
        points = self.stops.pop(t, [])
        points.sort(key=lambda p: p[0])
        first = points[0] if points else None
        repeated = any(x[0] == y[0] for x, y in zip(points, points[1:]))
        dep = first[3] if first and not repeated and not first[5] else None
        profile = None
        if dep is not None and len(points) >= 2 and all(
                p[1] and p[2] is not None and p[3] is not None and not p[5] and p[2] <= p[3]
                for p in points) and all(y[2] >= x[3] for x, y in zip(points, points[1:])):
            # Stop sequence values need not be consecutive; use their order.
            sig = hashlib.sha256(b"[")
            for i, p in enumerate(points):
                if i:
                    sig.update(b",")
                sig.update(_canonical([p[1], p[2] - dep, p[3] - dep]).encode())
            sig.update(b"]")
            profile = sig.hexdigest()
        self.profile_cache[t] = (dep, profile, {
            "first_stop_id": first[1] if first else None, "stop_count": len(points),
            "first_stop_times_line": first[4] if first else None,
            "last_stop_times_line": points[-1][4] if points else None,
            "stop_time_pattern_sha256": profile,
        })
        return self.profile_cache[t]


def _load(feed):
    with _archive(feed) as archive:
        return _Feed(archive, hashlib.sha256(feed).hexdigest())


def inspect_feed(feed: bytes) -> dict:
    """Inspect and fingerprint an in-memory, immutable GTFS schedule ZIP."""
    return _load(feed).metadata()


def _validated(items):
    if not isinstance(items, list) or not 1 <= len(items) <= 512:
        raise ValueError("Provide an array of 1–512 operator-entered notices")
    seen = set()
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("Each notice must be an object")
        n = {}
        for key in ("id", "date", "source", "kind"):
            value = item.get(key)
            if not isinstance(value, str) or not value.strip() or len(value) > 4096:
                raise ValueError(f"notice.{key}: non-empty text required (up to 4096 characters)")
            value.encode("utf-8")  # reject unpaired JSON surrogates before export
            n[key] = value if key == "id" else value.strip()
        if n["id"] in seen:
            raise ValueError(f"Duplicate notice id: {n['id']}")
        seen.add(n["id"])
        _date(n["date"], "notice.date")
        routes = item.get("routes")
        if (not isinstance(routes, list) or not routes or len(routes) > 8192 or
                any(not isinstance(k, str) or not k.strip() or len(k) > 4096 for k in routes) or
                ("*" in routes and routes != ["*"]) or len(set(routes)) != len(routes)):
            raise ValueError("notice.routes: use distinct route IDs or ['*'] for all routes")
        for k in routes:
            k.encode("utf-8")
        n["routes"] = sorted(routes)
        if n["kind"] == "reference":
            d = _date(item.get("reference_date"), "notice.reference_date").isoformat()
            if d == n["date"]:
                raise ValueError("reference_date must differ from the holiday date")
            n["reference_date"] = d
        elif n["kind"] == "window":
            for k in ("start", "end"):
                v = item.get(k)
                if not isinstance(v, str) or _clock(v, True) is None:
                    raise ValueError(f"notice.{k}: use a service-day time HH:MM[:SS]")
                n[k] = _fmt(_clock(v, True))
            if _clock(n["start"]) > _clock(n["end"]):
                raise ValueError("Window end precedes start: use 25:10, not 01:10, for the next morning")
        elif n["kind"] != "suspended":
            raise ValueError("notice.kind: expected suspended, reference or window")
        if set(item) - set(n):
            raise ValueError("Notice contains unsupported fields for its kind; scope by route IDs only")
        yield n


def _snapshot(feed, route, direction, day, budget):
    trips = feed.by_route.get(route, {}).get(direction, ())
    budget.spend(work=2*len(trips))
    services = {svc: budget.record(feed.service(svc, day))
                for svc in sorted({feed.trips[t][0] for t in trips})}
    ev = {"date": day.isoformat(), "coverage": feed.coverage(day), "calendar": list(services.values()),
          "trips": [], "scheduled_count": 0, "frequency_blocks": [], "issues": []}
    fixed, floating = [], []
    first = last = None
    for t in trips:
        svc, line = feed.trips[t]
        if not services[svc]["active"]:
            continue
        dep, profile, stop_ref = feed.profile(t)
        blocks = feed.blocks.get(t, ())
        ev["trips"].append(budget.record({"trip_id": t, "service_id": svc, "trips_line": line, **stop_ref,
                                          "template_departure" if blocks else "departure": _fmt(dep)}))
        if not blocks:
            if dep is None:
                ev["issues"].append(budget.record(f"{t}: missing or ambiguous first-stop departure time"))
                continue
            fixed.append((dep, dep + 1, 1, profile))
        for a, b, step, exact, fline in blocks:
            ev["frequency_blocks"].append(budget.record({"trip_id": t, "start": _fmt(a), "end_exclusive": _fmt(b),
                                                        "headway_secs": step, "exact_times": int(exact),
                                                        "frequencies_line": fline}))
            if exact:
                fixed.append((a, b, step, profile))
            else:
                floating.append((a, b, step, profile))
        if profile is None:
            ev["issues"].append(budget.record(f"{t}: incomplete ordered stop/time pattern for reference comparison"))
    for a, b, step, _ in fixed:
        count = (b - a + step - 1) // step
        ev["scheduled_count"] += count
        first = a if first is None else min(first, a)
        final = a + (count - 1) * step
        last = final if last is None else max(last, final)
    ev.update(first_departure=_fmt(first), last_departure=_fmt(last))
    return ev, fixed, floating


def _reference(fixed, floating):
    # Match multiplicity and calling pattern, not arbitrary trip/service IDs.
    times = Counter((s, p) for a, b, step, p in fixed for s in range(a, b, step))
    return times, Counter(floating)


def _verdict(notice, route_known, has_templates, ambiguous, direction, target, ref, comparison, budget):
    t, fixed, floating = target
    kind = notice["kind"]
    if not route_known:
        return "insufficient", "Notice route ID is not in routes.txt."
    days = [t] + ([ref[0]] if ref else [])
    if any(d["coverage"] == "outside" for d in days):
        return "outside", "Target or reference service day falls outside the feed coverage boundary."
    if any(d["coverage"] == "gap" for d in days):
        return "insufficient", "Date lies in an undeclared gap between calendar records."
    if not has_templates:
        return "insufficient", "No trip templates are linked to this route."
    if kind == "suspended":
        if t["trips"]:
            return "mismatch", "Calendar activates trips despite the published suspension."
        if ambiguous:
            return "insufficient", "Active trips have no direction_id; absence in this direction is unproven."
        return "match", "No trips in this scope are active on the announced service day."
    if ambiguous or (direction == UNKNOWN and any(d["trips"] for d in days)):
        return "insufficient", "Missing direction_id prevents directional attribution; inspect unassigned trips."
    if kind == "window":
        a, b = _clock(notice["start"]), _clock(notice["end"])
        comparison["inclusive_origin_window"] = [notice["start"], notice["end"]]
        if not t["trips"]:
            return "mismatch", "No active trips; the announced departure window requires service."
        if any(start < a or start + ((end-1-start)//step)*step > b for start, end, step, _ in fixed):
            return "mismatch", "A scheduled first-stop departure is outside the announced window."
        if any(end <= a or start > b for start, end, _, _ in floating):
            return "mismatch", "An entire frequency-service interval lies outside the announced window."
        if any(start < a or end-1 > b for start, end, _, _ in floating):
            return "insufficient", "A headway interval crosses a window edge; exact departures are not specified."
        if any("departure" in trip and trip["departure"] is None for trip in t["trips"]):
            return "insufficient", "A trip has no unambiguous first-stop departure time."
        return "match", "Scheduled departures and any headway intervals fit the announced origin window."
    other, other_fixed, other_floating = ref
    if any(d["issues"] for d in days):
        return "insufficient", "Incomplete stop/time evidence prevents a reference-pattern comparison."
    if not t["trips"] and not other["trips"]:
        return "insufficient", "Neither date has active trips in this direction; no reference pattern to verify."
    if max(t["scheduled_count"], other["scheduled_count"]) > MAX_EVENTS:
        return "insufficient", "Too many scheduled departures to compare safely in one direction."
    budget.spend(work=t["scheduled_count"]+other["scheduled_count"])
    x, xf = _reference(fixed, floating)
    y, yf = _reference(other_fixed, other_floating)
    comparison["extra_scheduled"] = sum((x-y).values())
    comparison["missing_scheduled"] = sum((y-x).values())
    comparison["extra_headway_blocks"] = sum((xf-yf).values())
    comparison["missing_headway_blocks"] = sum((yf-xf).values())
    for name, delta in (("extra_examples", x-y), ("missing_examples", y-x)):
        comparison[name] = [{"departure": _fmt(s), "pattern_sha256": p, "count": n}
                            for (s, p), n in sorted(delta.items())[:12]]
    if x != y or xf != yf:
        return "mismatch", "Published origin departures, stop/time patterns, or frequency blocks differ from reference."
    return "match", "Published departures, ordered stop/time patterns and headway blocks match the reference day."


def audit(feed: bytes, notices: list[dict]) -> dict:
    """Reconcile operator expectations and retain source rows for human review."""
    checked = list(_validated(notices))
    data = _load(feed)
    result = data.metadata()
    rows = []
    budget = _Budget()
    budget.spend(items=len(result["routes"]), size=len(_canonical(result)))
    for n in checked:
        # Share the canonical prefix so a many-route notice does not need a
        # full JSON serialization and hash per direction; row IDs are unchanged.
        hash_base = hashlib.sha256(_canonical([data.sha, n]).encode()[:-1])
        notice_size = len(_canonical(n))
        target_day = _date(n["date"], "date")
        ref_day = _date(n["reference_date"], "reference_date") if n["kind"] == "reference" else None
        for route in sorted(data.names) if n["routes"] == ["*"] else n["routes"]:
            dirs = data.by_route.get(route, {})
            budget.spend(work=len(dirs.get(UNKNOWN, ())))
            unknown_services = {data.trips[t][0] for t in dirs.get(UNKNOWN, ())}
            unknown_active = any(data.service(s, d)["active"] for s in unknown_services
                                 for d in (target_day, ref_day) if d)
            for direction in sorted(dirs) or [UNKNOWN]:
                if len(rows) >= 25000:
                    raise ValueError("Audit exceeds 25000 directional findings: narrow the notice batch")
                budget.spend(items=1, size=notice_size+len(_canonical([n["source"], n["id"], route]))+1024)
                target = _snapshot(data, route, direction, target_day, budget)
                ref = _snapshot(data, route, direction, ref_day, budget) if ref_day else None
                comparison = {"kind": n["kind"]}
                status, summary = _verdict(n, route in data.names, bool(dirs), unknown_active and direction != UNKNOWN,
                                           direction, target, ref, comparison, budget)
                budget.record(comparison)
                evidence = {"target": target[0], "comparison": comparison, "notice": n,
                            "coverage_boundary": result["coverage"]}
                if ref:
                    evidence["reference"] = ref[0]
                row_hash = hash_base.copy()
                row_hash.update(b","+_canonical([route, direction]).encode()[1:])
                rows.append({"id": row_hash.hexdigest(),
                             "notice_id": n["id"], "date": n["date"], "route_id": route,
                             "direction": direction, "status": status, "summary": summary,
                             "evidence": evidence, "source": n["source"]})
    result["rows"] = rows
    return result
