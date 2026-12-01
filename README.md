# Holiday Service Desk

[![Holiday Service Desk — operator workbench preview](docs/media/cover.png)](https://master-626.github.io/holiday-service-desk/)

[中文说明](README.zh-CN.md) · [Watch the 20-second walkthrough](https://master-626.github.io/holiday-service-desk/) · [Download](https://github.com/Master-626/holiday-service-desk/releases/latest) · [CI](https://github.com/Master-626/holiday-service-desk/actions/workflows/verify.yml)

**When a holiday bulletin promises “Sunday service,” which routes in the published feed actually have the Sunday pattern?** An operator enters the bulletin and an explicit reference date. The desk compares the two service days, shows the calendar rules and departures behind each finding, and keeps the human follow-up separate from the computed result.

This is a desk for schedule publishers and passenger-information editors. It does not scrape announcements, route passengers, modify GTFS, or infer what operated in real time. The [Cal-ITP study and comparison with existing tools](docs/research.md) explain why this workflow needs more than feed validation.

## Open the desk offline

Requires **Python 3.10+** and a modern browser. No account, JavaScript build, package index or network connection is needed at runtime.

1. Download **holiday-service-desk-1.0.0.pyz** and **SHA256SUMS.txt** from the [release](https://github.com/Master-626/holiday-service-desk/releases/tag/v1.0.0). Compare the digest with `sha256sum` or PowerShell `Get-FileHash`.
2. Run `python holiday-service-desk-1.0.0.pyz serve --open`. Or run it without `--open` and use the printed loopback URL. If the port is busy, add `--port 0`.
3. Start with the fictional Wickwater example. **Workspace → Choose feed ZIP** starts a separate review with no notices. Add the source, service date, route IDs and expected pattern in **Notice register**. Choosing **Save and check** recalculates the ledger.
4. Select a route and direction on **Review board**. Read **Inspect full source evidence**, then **Record review decision**: reviewer, disposition and note. A mismatch is not an order to alter either publication.
5. **Export report** writes every row, including rows hidden by filters. **Workspace → Save session** is different: it keeps the feed, notices and decisions together so you can resume. **Save before closing the tab.** The desk has no server-side database.

Prefer an installed command? From the same release: `python -m pip install --no-index holiday_service_desk-1.0.0-py3-none-any.whl`, then `holidaydesk serve --open`. From a source checkout: `python -m holidaydesk serve --open`.

## What the ledger tells you

| Operator claim | What the desk compares |
|---|---|
| **No service** | Does the calendar activate trip templates for the route/direction on the named service day? A retained weekday rule can contradict a closure. |
| **Same as a reference date** | Compares departure multiplicity, ordered stops, relative arrival/departure times and frequency blocks. Different trip IDs alone are not a difference. Supply an actual date, not the word “Sunday.” |
| **Departure window** | Requires service and checks first-stop departures against inclusive bounds. Neither endpoint is a promised trip. A crossing approximate-headway interval cannot certify an exact departure. |

**Match** and **mismatch** describe the feed relative to the entered claim. **Insufficient** means the available evidence does not support a directional decision. **Outside coverage** is separate: a date beyond the feed boundary is not evidence of no service. The desk retains extended hours such as 25:10; a frequency template is not counted as a second trip.

The original 4-route, 5-notice example produces **8 rows: 3 match, 2 mismatch, 1 insufficient, 2 outside**. H1 retains weekday service after a suspension notice. A2 removes weekdays and adds Sunday service. N7 departs at 25:10. Q4 has a headway interval but no direction. See the [example packet](https://master-626.github.io/holiday-service-desk/example-ledger.html), [fixtures and independent checks](docs/examples.md), and [license notices](holidaydesk/data/DATA-NOTICES.md).

## CLI and integration

```sh
python -m holidaydesk demo winter-case
python -m holidaydesk inspect winter-case/demo.zip
python -m holidaydesk audit winter-case/demo.zip winter-case/demo-notices.json --format html --out review.html
python -m holidaydesk audit winter-case/demo.zip winter-case/demo-notices.json --format csv --out ledger.csv
python -m holidaydesk audit winter-case/demo.zip winter-case/demo-notices.json --fail-on-findings
```

JSON is the default output. Each finding carries the notice ID, service date, route, direction, source, status and evidence. Output files must be **new**. Exit codes: **0** completed; **2** invalid input/IO/usage; **3** completed with non-match rows when requested. A single notice looks like:

```json
[{"id":"WIN-02","date":"2026-12-25","routes":["A2"],"kind":"reference","reference_date":"2026-12-20","source":"Wickwater circular W-16 §2 (fictional)"}]
```

For a closure use `"kind":"suspended"`; for a window add `"kind":"window","start":"24:00","end":"25:15"`. Use `["*"]` for all feed routes. Reviewers can use a document citation instead of a URL; sources are not fetched. For the loopback API, fingerprints, data boundaries and exported fields see [Architecture and contract](docs/architecture.md).

## Rebuild and verify

```sh
python -m unittest discover -s tests -v
python tools/package_smoke.py
python tools/build.py
```

The builder uses explicit package members, fixed ZIP metadata and no third-party build backend. The resulting wheel and zipapp each include the workbench, fixtures and upstream sample notice. Compare `dist/SHA256SUMS.txt` with the release for the **same tag**. Browser QA for contributors: `npm ci --ignore-scripts && npm run test:browser` with Chrome installed; override `CHROME_PATH` / `PYTHON` when needed. The separately licensed real-file test is opt-in and hash-pinned; CI does not fetch external feeds.

**License:** MIT for the software, original exercise and media. The unchanged standard sample has its own Apache-2.0 notice. AI-assisted development; screenshots and film are captures of the running software with labeled fictional inputs, not agency endorsements.
