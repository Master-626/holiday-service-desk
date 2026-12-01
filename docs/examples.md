# Bench book: three reproducible feed exercises

These are operator-facing test cases. Load the included demo in the desk; or run the following from the source checkout. Use fresh filenames for exports.

```sh
python -m holidaydesk audit holidaydesk/data/demo.zip holidaydesk/data/demo-notices.json --format html --out winter-review.html
python -m holidaydesk audit holidaydesk/data/dates-only.zip holidaydesk/data/dates-only-notices.json
python -m holidaydesk audit holidaydesk/data/standard-sample.zip holidaydesk/data/standard-notices.json
python -m unittest discover -s tests -p test_examples.py -v
```

## 1. Friday holiday, four routes

Read [the fictional notice](../holidaydesk/data/exercise-bulletins.md) before opening the [Wickwater exercise](../holidaydesk/data/demo.zip). The [five transcribed claims](../holidaydesk/data/demo-notices.json) produce eight direction-level findings:

| Claim | Expected finding | Open these records |
|---|---|---|
| WIN-01 · H1 suspended 25 Dec | Mismatch, directions 0 and 1 | H-WD's weekly Friday rule survives. The H-WD exception on **24** Dec does not apply to **25** Dec. Look up harbor-0705 and harbor-1740. |
| WIN-02 · A2 as Sunday, 20 Dec | Match, directions 0 and 1 | On the 25th, calendar_dates.txt:2 removes A-WD; line 3 adds A-SUN. Compare the 10:15 and 14:30 origins and their stop/time patterns to the specified reference day. |
| WIN-03 · N7 special hours | Match, direction 0 | pier-2510 departs at **25:10** on the **24 Dec service day**. Do not move this trip to the 25 Dec ledger. |
| WIN-04 · Q4 special hours | Insufficient, unknown direction | A 15-minute headway block, exact_times=0, covers 18:00–21:00 (exclusive end). There is no fixed departure list and no direction ID. Do not assign it to direction 0 or infer exact departures. |
| WIN-05 · H1 suspended 1 Jan | Outside coverage, directions 0 and 1 | feed_info.txt ends on 31 Dec. No matching trips beyond that date do not prove a suspension. |

Try reviewing WIN-01: record that the schedule editor should check which source is current. The evidence itself continues to say “mismatch.” Save a session before closing the desk. Reopen the file and export HTML for a readable record or JSON for the full evidence structure. This is a review handoff; it does not fix a feed.

## 2. No weekly calendar

[Dates-only ZIP](../holidaydesk/data/dates-only.zip) has no calendar.txt. It enumerates specific operating dates with calendar_dates.txt, and feed_info.txt declares full December coverage. Both H1 directions are absent on the 25th, A2's two directions have departures within 10:00–15:00, and H1 has active trips on the 29th despite the test suspension. The [separate notice file](../holidaydesk/data/dates-only-notices.json) produces four matches and two mismatches.

The fictional ZIPs are generated from a [single offline recipe](../holidaydesk/data/build_fixtures.py). The tests rebuild in memory and compare the complete bytes, without replacing files.

## 3. Official GTFS example, historical dates

The unmodified [standard sample](../holidaydesk/data/standard-sample.zip) is the complete sample linked from [GTFS.org](https://gtfs.org/getting-started/example-feed/), not a splice of the website's independent snippets. It is teaching data, not a current or actual agency feed. Our separate [controls](../holidaydesk/data/standard-notices.json) name route AB:

- **2007-06-04:** FULLW is normally active, but calendar_dates.txt:2 removes it. Both directions match a synthetic suspension claim.
- **2007-06-05:** the removal is no longer active; AB1 and AB2 return. Both directions contradict the same synthetic claim.

See [data notices and upstream license](../holidaydesk/data/DATA-NOTICES.md). ZIP SHA-256: `46404f91b8f852bf1037f7901abc215d91d1bbe2a4362c5b02a3f9ced53c8d65`.

## Separately verified on a real operator file (not redistributed)

A local, read-only integration test used a producer-issued Union Pearson Express GTFS Schedule ZIP. No genuine holiday notice was supplied. This is a parser/aggregation control, **not** an allegation about Metrolinx, an audit of its announcements, or a record of service actually operated.

| Receipt | Value |
|---|---|
| File producer | [Metrolinx open data](https://www.metrolinx.com/en/about-us/open-data); [publisher download and Access and Use Agreement](https://www.gotransit.com/en/partner-with-us/software-developers); [Open Government Licence – Ontario – Metrolinx](https://assets.metrolinx.com/image/upload/v1663237565/Documents/Metrolinx/Open-Government-Licence-Ontario-Metrolinx.pdf) |
| Snapshot | Version 20261117104023, 921,400 bytes; declared service dates 2026-11-17 through 2027-05-16 |
| SHA-256 | `601c23ab7fb80d54f9e5776eb5f73283fee61d6db41338fede906cadd9680ae9` |
| Exercise | Route UP on 2026-11-18; use a deliberately synthetic suspension claim. Independently count trips for the active service ID in trips.txt. |
| Observed | 28,530 input trip rows. Direction 0: 81 scheduled trips; direction 1: 79. Both findings are mismatches against the **synthetic** claim. SHA-256 before and after the audit is unchanged. |

To repeat, obtain the **same** file under the publisher's terms, set `HOLIDAYDESK_UP_EXPRESS_ZIP` to its local path, then run the example test command at the top of this page. Without that environment variable, the real-file test is skipped; the three included exercises always run. A different SHA is deliberately rejected. The producer updates its URL; do not treat a later version as verification of this receipt.

**Publisher acknowledgment.** Data used in this product or service is provided with the permission of Metrolinx. Metrolinx makes no representations or warranties of any kind, express or implied, with respect to the Data and assumes no responsibility for the accuracy or currency of the data used in this product or service.

## 中文速查

原创练习是虚构的 Wickwater 公告，不是乘车信息。H1 的工作日例外加在 24 日，不能证明 25 日停运；A2 在 25 日撤销工作日班并增加星期日班，须与公告指名的 20 日对比；N7 的 25:10 属于 24 日运营日。Q4 缺方向、只给近似班距，不能据此给出具体时刻；1 月 1 日超出 12 月数据有效期。另有仅用 calendar_dates 的练习和带 Apache-2.0 许可的标准小样例。真实运营方快照只作本地兼容性核验，测试中的停运假设不是该机构的公告。
