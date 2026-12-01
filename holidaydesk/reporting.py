"""Fingerprint an audit and export a human review without changing the evidence."""
import csv
import hashlib
import html
import io
import json

from . import __version__
from .engine import audit

FORMATS = {"html": "text/html; charset=utf-8", "csv": "text/csv; charset=utf-8",
           "json": "application/json; charset=utf-8"}
STATES = {"confirmed": "Reviewed", "follow_up": "Follow up", "dismissed": "Dismissed"}
LABELS = {"match": "Matches notice", "mismatch": "Differs from notice",
          "outside": "Outside coverage", "insufficient": "Insufficient evidence"}


def canonical(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def dossier(feed, notices):
    if not isinstance(notices, list) or not 1 <= len(notices) <= 250:
        raise ValueError("Provide 1–250 notice objects for an audit.")
    if not all(isinstance(n, dict) for n in notices):
        raise ValueError("Every notice must be a JSON object.")
    out = audit(feed, notices)
    stamp = hashlib.sha256(canonical([__version__, out["feed_sha256"], notices]).encode()).hexdigest()
    return {**out, "schema_version": 1, "engine_version": __version__, "audit_id": stamp, "notices": notices}


def checked_decisions(a, decisions):
    if not isinstance(decisions, dict):
        raise ValueError("Decisions must be an object keyed by row ID.")
    ids = {row["id"] for row in a["rows"]}
    result = {}
    for key, value in decisions.items():
        if key not in ids or not isinstance(value, dict) or value.get("audit_id") != a["audit_id"]:
            raise ValueError("Stale decision: import the matching feed and notices, or clear the decision.")
        if value.get("state") not in STATES:
            raise ValueError("Unknown decision state.")
        item = {"state": value["state"], "audit_id": a["audit_id"]}
        for field in ("reviewer", "note"):
            s = value.get(field)
            if not isinstance(s, str) or not s.strip() or len(s) > 4000:
                raise ValueError("A decision needs a named reviewer and note (1–4000 characters each).")
            item[field] = s.strip()
        result[key] = item
    return result


def _sheet(value):
    s = str(value)
    return "'" + s if s and (s.lstrip()[:1] in ("=", "+", "-", "@") or s[:1] in "\t\r\n") else s


def export(a, decisions, fmt):
    decisions = checked_decisions(a, decisions)
    if fmt == "json":
        return (json.dumps({**a, "decisions": decisions}, ensure_ascii=False, indent=2) + "\n").encode()
    fields = ("id", "notice_id", "date", "route_id", "direction", "status", "summary", "source")
    if fmt == "csv":
        f = io.StringIO(newline="")
        w = csv.writer(f)
        w.writerow((*fields, "decision", "reviewer", "note", "notice_json", "evidence_json", "feed_sha256", "audit_id"))
        notices = {n["id"].strip(): n for n in a["notices"]}
        for r in a["rows"]:
            d = decisions.get(r["id"], {})
            w.writerow([_sheet(r[k]) for k in fields] +
                       [_sheet(d.get(k, "")) for k in ("state", "reviewer", "note")] +
                       [canonical(notices[r["notice_id"]]), canonical(r["evidence"]), a["feed_sha256"], a["audit_id"]])
        return ("\ufeff" + f.getvalue()).encode()
    if fmt != "html":
        raise ValueError("Choose html, csv or json.")
    h = lambda x: html.escape(str(x), quote=True)
    chunks = ["""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Holiday Service Desk · evidence ledger</title><style>
*{box-sizing:border-box}body{max-width:1050px;margin:auto;padding:4vw;background:#f5f2e9;color:#172b38;font:16px/1.6 system-ui}
header{border-top:9px solid #182d39}h1{font:clamp(36px,6vw,70px)/1 Georgia,serif;margin:.4em 0}
article,details{background:#fffdf7;border:1px solid #b8c2bf;padding:1rem;margin:1rem 0}article details{background:#f5f4ef}
aside,code,pre{overflow-wrap:anywhere;white-space:pre-wrap}small,b{letter-spacing:.05em}h2{margin:0}summary{cursor:pointer}dd{margin:0 0 .55em}dt{font-weight:bold}
@media print{body{padding:0}article{break-inside:avoid}details{display:block}}</style>
<header><p>OPERATIONS RECORD &nbsp; / &nbsp; STATIC SCHEDULE</p><h1>Holiday evidence ledger</h1>
<p>Operator-entered notices compared with a local schedule. A review decision annotates, but never replaces, the computed result. This is not a statement of actual operations.</p></header>""",
        f'<aside>{len(a["rows"])} evidence rows · {len(decisions)} reviewed<br>Feed SHA-256: <code>{h(a["feed_sha256"])}</code><br>Audit ID: <code>{h(a["audit_id"])}</code></aside>',
        '<details><summary>Operator-entered notice register</summary><pre>'+h(json.dumps(a["notices"],ensure_ascii=False,indent=2))+'</pre></details>']
    for r in a["rows"]:
        d = decisions.get(r["id"], {})
        chunks.append(f'<article><small>{h(r["date"])} &nbsp; / &nbsp; NOTICE {h(r["notice_id"])}</small><h2>{h(r["route_id"])} · direction {h(r["direction"])}</h2><p><b>{h(LABELS[r["status"]])}</b> — {h(r["summary"])}</p><dl><dt>Source</dt><dd>{h(r["source"])}</dd><dt>Human decision</dt><dd>{h(STATES.get(d.get("state"), "Unreviewed"))} {h(d.get("reviewer",""))} {h(d.get("note",""))}</dd></dl><details><summary>Inspect service-day evidence</summary><pre>{h(json.dumps(r["evidence"], ensure_ascii=False, indent=2))}</pre></details><small>Row {h(r["id"])}</small></article>')
    return ("".join(chunks)+"</html>\n").encode()
