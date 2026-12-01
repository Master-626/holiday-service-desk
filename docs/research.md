# Why a holiday desk?

A file can conform to GTFS yet contradict the notice hanging on an operator’s website. A route can also match its notice while the notice itself is wrong. The question for this desk is **which published records need a person to reconcile?** It is not “is the feed valid?” or “which bus should I take?”

## Observed problem

The [Cal-ITP holiday service study](https://www.calitp.org/assets/Cal-ITP-2023-Holiday-Service-Transit-Traveler-Information-Research.pdf) compared agency websites with GTFS Schedule over selected holidays from late 2023 to early 2024. Of 187 California agencies reviewed, 74% had at least one apparent inconsistency (executive summary). During follow-up, 24 agencies were contacted and 18 replied; in at least one case, it was the website, not the schedule, that needed correction (printed report section “Outreach to Transit Agencies”, PDF pp. 24–25). These are findings about the study sample and period, not a general error rate or evidence of missed trips.

**Design inference:** accept a dated, sourced statement from a reviewer, keep the supplied feed untouched, and retain the file rows for another person to inspect. A discrepancy is a prompt to contact the owner of the conflicting record, not an instruction to delete service. Never infer a Sunday pattern from a holiday name.

## Use these tools together

| Question | Appropriate tool | What this desk adds |
|---|---|---|
| Does the feed follow GTFS rules and best practices? | [MobilityData’s GTFS Schedule Validator](https://github.com/MobilityData/gtfs-validator) runs structural and semantic checks and produces notices. | A manually scoped holiday claim is an external input. Valid GTFS can still contradict it. This desk is not a replacement validator. |
| Which days or periods have service across feeds? | [gtfstools calendar overlap](https://ipea.github.io/gtfstools/articles/calendar_overlap.html) compares feed-wide days or periods; it can return trip counts. | Route/direction evidence for a particular notice, optional comparison to another specific service day, and separate human disposition. Equal trip counts need not mean the same departures. |
| Does a public notice agree with this static feed for a specific route and direction? | Holiday Service Desk, offline. | Capture the source and exact reference date or departure window; inspect calendar overrides, first-stop times and frequency blocks before recording a decision. |
| What service is running right now? | The operator’s verified live information. | Out of scope. No web scraping, GTFS-RT, passenger routing, or claims about actual operations. |

The [GTFS Schedule reference](https://gtfs.org/documentation/schedule/reference/) is the basis for service-day dates, optional direction identifiers, frequency service, exceptions, and explicit feed coverage. The comparison rules and conservative “insufficient” state are product decisions, not additions to the specification.

## 中文摘要

Cal-ITP 在特定时段比较了 187 家加州机构的节日说明与静态班表。其后联系的 24 家中有 18 家回复；有时要纠正的是公告而非 GTFS。此处不估算实际客流，也不把研究比例外推到其他地区。工作台保留运营方确认的公告、指定运营日与逐线证据，由人决定是否跟进。格式合规工具和跨 feed 服务日期统计仍各有用途；本工具不取代它们，也不提供实时出行建议。
