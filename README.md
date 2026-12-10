# Holiday Service Desk

[![Holiday Service Desk — operator workbench preview](docs/media/cover.png)](https://master-626.github.io/holiday-service-desk/)

[中文说明](README.zh-CN.md) · [Watch the 20-second walkthrough](https://master-626.github.io/holiday-service-desk/) · [Download](https://github.com/Master-626/holiday-service-desk/releases/latest) · [CI](https://github.com/Master-626/holiday-service-desk/actions/workflows/verify.yml)

**When a holiday bulletin promises “Sunday service,” which routes in the published feed actually have the Sunday pattern?** An operator enters the bulletin and an explicit reference date. The desk compares the two service days, shows the calendar rules and departures behind each finding, and keeps the human follow-up separate from the computed result.

This is a desk for schedule publishers and passenger-information editors. It does not scrape announcements, route passengers, modify GTFS, or infer what operated in real time. The [Cal-ITP study and comparison with existing tools](docs/research.md) explain why this workflow needs more than feed validation.

Start with a **local GTFS ZIP and a dated, sourced notice**. The result is a route/direction ledger with calendar and stop-time evidence, plus a separate human review record. Use the browser to investigate findings and save a resumable session, or the CLI to produce repeatable JSON, CSV and standalone HTML reports. All processing stays on your machine; the Python application has no third-party runtime dependencies.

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
python -m holidaydesk audit winter-case/demo.zip winter-case/demo-notices.json --summary --out review.json
```

JSON is the default output. Each finding carries the notice ID, service date, route, direction, source, status and evidence. Output files must be **new**. Exit codes: **0** completed; **2** invalid input/IO/usage; **3** completed with non-match rows when requested. With `--fail-on-findings`, the complete report is still written before exit **3**.

Add **`--summary`** for a quick count after a successful export. It writes one line to **stderr**, so redirected JSON, CSV and HTML remain unchanged. Zero-count statuses are included; the bundled demo produces:

```text
Summary: 8 rows; match=3; mismatch=2; insufficient=1; outside=2
```

It works with stdout, `--out` and `--fail-on-findings`. Failed input validation or an existing output path returns **2** without printing a success summary.

A single notice looks like:

```json
[{"id":"WIN-02","date":"2026-12-25","routes":["A2"],"kind":"reference","reference_date":"2026-12-20","source":"Wickwater circular W-16 §2 (fictional)"}]
```

For a closure use `"kind":"suspended"`; for a window add `"kind":"window","start":"24:00","end":"25:15"`. Use `["*"]` for all feed routes. Reviewers can use a document citation instead of a URL; sources are not fetched. For the loopback API, fingerprints, data boundaries and exported fields see [Architecture and contract](docs/architecture.md).

Notice IDs are exact identifiers: `"WIN-02"` and `" WIN-02 "` are distinct. Keep them consistent when preparing notice registers or joining exports. Route scopes use GTFS route IDs, not display names; a reference notice needs a different, explicit service date.

## Rebuild and verify

Run from the repository root with Python 3.10+; the browser check also needs Node 22 and Chrome. Install the pinned contributor tools once:

```sh
python -m pip install -r requirements-dev.txt
npm ci --ignore-scripts
```

Then run the checks and build:

```sh
python -m ruff check .
python -m pytest
python -m unittest discover -s tests -v
npm test
python tools/package_smoke.py
python tools/build.py
```

`npm test` runs the existing `npm run test:browser` workbench check against a new loopback server. Override `CHROME_PATH` / `PYTHON` when needed, for example `CHROME_PATH=/usr/bin/chromium npm test` on Linux with Chromium. Both `pytest` and `python -m pytest` work from the repository root, and the full Python suite remains compatible with standard-library unittest discovery. CI runs lint, pytest, unittest and packaging checks on Linux/Windows, plus the browser check on Linux, for pushes to `main` and pull requests.

The application, tests and builder do not download feeds or contact external services. Contributor dependency installation may need a package index; for an offline machine, pre-stage the pinned Python packages, locked npm packages and browser. The separately licensed real-file test is opt-in via `HOLIDAYDESK_UP_EXPRESS_ZIP`, reads only a local hash-pinned snapshot, and is skipped when that variable is unset.

The builder uses explicit package members, fixed ZIP metadata and no third-party build backend. The resulting wheel and zipapp each include the workbench, fixtures and upstream sample notice. Compare `dist/SHA256SUMS.txt` with the release for the **same tag**; a modified checkout produces different digests. `tools/package_smoke.py` checks that two builds from the same checkout are byte-identical and that the zipapp runs outside the source tree.

## 中文摘要

节日班表核对台在本机比较运营公告与 GTFS 静态班表，按线路、方向和运营日保留可复核证据。支持停运、参照具体日期和首站发车窗口三种预期；人工处置意见与计算结果分开保存。Python 运行时无需第三方依赖，浏览器工作台仅连接本机服务。

CLI 新增 `audit --summary`，在 stderr 输出总行数及四类状态计数，不影响 JSON、CSV、HTML 报告或既有退出码。使用 `--out` 时须指定新文件；浏览器里继续工作应保存 session，而非只导出报告。完整中文操作和验证命令见[中文说明](README.zh-CN.md)。

**License:** MIT for the software, original exercise and media. The unchanged standard sample has its own Apache-2.0 notice. AI-assisted development; screenshots and film are captures of the running software with labeled fictional inputs, not agency endorsements.
