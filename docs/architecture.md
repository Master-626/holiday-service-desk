# Evidence contract

```text
Operator enters dated, sourced notice ─────┐
Local GTFS ZIP → SHA-256 → CSV readers ────┤
                                         ├─ resolve calendar for target [and reference]
                                         ├─ group by route_id + direction_id
                                         ├─ compare service-day origin times / stop-time profiles
                                         └─ findings + source rows → separate human decisions
                                                                      ↓
                                                           HTML / CSV / JSON / session
```

## Data and authority

* `engine.inspect_feed(bytes)` reads supported tables from the root of a UTF-8 or UTF-8-BOM ZIP, never extracting or mutating it. `engine.audit(bytes, notices)` returns route metadata, coverage, the byte-level feed SHA and directional rows. Physical CSV line numbers include the header; for multiline records the reference is the final physical line.
* `calendar.txt` gives a weekly baseline within its date interval. A dated `calendar_dates.txt` addition/removal overrides it. A dates-only file is supported. Explicit feed start/end bounds take priority. Without them, a gap between supported ranges with no exception date remains insufficient; outside the overall bounds is a separate status. These are audit policies, not GTFS validation rules.
* The unit is a **service day in the feed**, not a timestamp in the machine's timezone. Hours over 24 retain their day. No DST, civil-midnight or live-location conversion is performed. Direction 0/1 has no universal inbound/outbound meaning. Empty direction is retained as unknown, not mapped to 0.
* For a reference date the desk compares a multiset of first-stop departures and ordered **stop IDs + arrival/departure offsets**. Thus different trip IDs can agree and equal counts can disagree. Missing intermediate timings may prevent comparison even when the feed is legitimate. These checks do **not** equate every GTFS field: fares, accessibility, pickup/drop-off policy, headsigns, geometry and through-service are not certified. On-demand and flexible patterns are not resolved into exact routes or times.
* For exact frequency service, `start_time` is included and `end_time` excluded; the template itself is not an extra departure. Inexact frequency service stays a block with a headway rather than an invented departure list. Distinct inexact block representations are compared as published, not as proof of differently operated service.
* Suspension tests ask about active trip templates, not ridership. An active trip with no direction can still disprove a route-wide suspension; its evidence is labeled unknown. A missing route or lack of trip templates cannot confirm a closure.

## Local interfaces

The standard-library server binds only to 127.0.0.1. It serves a fixed set of assets; no uploads are persisted, no notice URL is fetched, no external scripts or fonts are loaded. Keep the workbench on a trusted local machine. It is not an authenticated multi-user web service.

| Endpoint | Contract |
|---|---|
| GET /api/demo | Returns fictional `feed_name,feed_base64,notices`. |
| POST /api/inspect | JSON `{feed_base64}` → routes, hash, coverage. |
| POST /api/audit | JSON `{feed_base64,notices}` → `schema_version,engine_version,audit_id,feed_sha256,routes,coverage,notices,rows`. |
| POST /api/export | Same inputs plus `format` (html/csv/json), `decisions` (possibly empty object); recomputes and checks decisions before returning bytes. |

Request bodies are same-origin JSON. Input errors return 400 with an `error` string; oversized HTTP bodies return 413. Browser feed uploads: 36 MiB. CLI compressed ZIP: 48 MiB; expanded sum: 128 MiB, 512 members, 600,000 records per parsed table. The workbench and CLI accept at most 250 notices per audit. A cumulative evidence budget also caps record count, comparison work and estimated result bytes. Split broad requests by route/day if a limit is hit. A structurally unreadable feed fails import, not “no service.”

## Evidence, review and recovery

A row carries `id, notice_id, date, route_id, direction, status, summary, source, evidence`. Evidence stores the target and, when relevant, reference day, calendar decisions with source lines, active trip references, first/last exact departures, frequency blocks, comparison counts and issues. Reference differences include bounded examples. For a complete audit keep the original ZIP alongside the exported report.

The row ID binds the feed, normalized notice, route and direction. The audit ID binds engine version, feed hash and the entire entered notice array (including order). A decision is keyed by row ID and includes `state` (confirmed/follow_up/dismissed), `reviewer`, `note` and `audit_id`. A change in fingerprint invalidates saved decisions. These digests guard against accidental reuse; **they are not a digital signature or proof of reviewer identity**.

A version-1 session contains only the feed name and bytes (base64), notice register and decisions. Import recomputes findings. The UI only swaps workspaces after full validation: an invalid ZIP, stale decision or broken session leaves the current tab intact. Every edit stays in memory until a session download. There is no crash-proof autosave or server database. A report is not a resumable session.

HTML is a standalone file with expandable source evidence. CSV carries review columns, JSON evidence and fingerprints; cells that look like spreadsheet formulas are prefixed for safe display. JSON retains the original values. The CLI refuses existing output paths, including its input. New files are atomically published using a hard link on a supporting filesystem. Use NTFS, APFS or a normal Linux filesystem; FAT-style volumes may not support atomic output, so write locally and copy the completed report.
