"""Turn a browser-read record into a reading (ARCH2, browser-read record).

Rules enforced here: signed out means every value is ``not_read``; totals come
from ``totals`` and never from summed rows; exactly 1,000 rows is truncated; a
zero total needs a second reading that also shows zero, unless the console showed
an explicit no-issues statement (``explicit_none``); a 7-day column needs a
window of exactly seven days that the data covers.
"""

from __future__ import annotations

from datetime import timedelta

from .. import envelope
from ..minischema import errors, load_schema, validate as validate_schema
from . import COLUMNS, ROW_CAP, BadInput, not_read, number, parse_day, reading

CAVEAT = "browser reading: lowest grade of evidence"
MCP_CAVEAT = "interactive read through a connected data server: lowest grade of evidence"
# Only these can be shown as an explicit "no issues detected" statement.
NONE_METRICS = ("manual_actions", "security_issues")
ALLOWED_ACCESS = ("browser", "mcp", "csv")
# metric in ``totals`` -> (run-record column, needs a 7-day window)
METRICS = {
    "search_performance": {"clicks": ("google_clicks_7d", True),
                           "impressions": ("google_impressions_7d", True)},
    "search_ai_performance": {"clicks": ("google_ai_clicks_7d", True),
                              "impressions": ("google_ai_impressions_7d", True)},
    "index_totals": {"indexed": ("google_indexed", False),
                     "manual_actions": ("google_manual_actions", False),
                     "security_issues": ("google_security_issues", False)},
    "bing_performance": {"clicks": ("bing_clicks_7d", True),
                         "impressions": ("bing_impressions_7d", True),
                         "indexed": ("bing_indexed", False)},
    "bing_ai_performance": {"citations": ("bing_ai_citations_7d", True)},
    "links": {"linking_domains": ("linking_domains", False)},
    "analytics": {"sessions_ai": ("sessions_ai_7d", True),
                  "sessions_organic": ("sessions_organic_7d", True)},
}
DATE_COLUMNS = {"search_performance": "google_data_date", "bing_performance": "bing_data_date"}


def check_record(record: object, capability: str) -> None:
    """Raise BadInput unless the record matches the schema and the capability."""
    problems = errors(validate_schema(record, load_schema("browser-read")))
    if problems:
        detail = "; ".join(f"{p.path or '(record)'}: {p.message}" for p in problems[:8])
        raise BadInput(f"not a browser-read record: {detail}")
    if record["capability"] != capability:
        raise BadInput(f"the record is for {record['capability']}, not {capability}")
    unknown = sorted(set(record["totals"]) - set(METRICS.get(capability, {})))
    if unknown:
        known = ", ".join(METRICS.get(capability, {})) or "none"
        raise BadInput(f"unknown totals for {capability}: {', '.join(unknown)} (known: {known})")
    for metric in record.get("explicit_none") or []:
        if metric not in NONE_METRICS or metric not in METRICS.get(capability, {}):
            raise BadInput(f"explicit_none: {metric!r} is not an issue count of {capability} "
                           f"(issue counts: {', '.join(NONE_METRICS)})")
        if record["totals"].get(metric) not in (None, 0):
            raise BadInput(f"explicit_none names {metric}, but totals shows "
                           f"{record['totals'][metric]}")


def _window_problem(record: dict, through) -> str | None:
    span = record.get("date_range") or {}
    start, end = parse_day(span.get("from")), parse_day(span.get("to"))
    if not start or not end:
        return "the record states no date range"
    length = (end - start).days + 1
    if length != 7:
        return f"window is {length} days, not 7"
    if through is None:
        return "the data date is unknown"
    if through < end:
        return f"data ends {through.isoformat()}, before the window's last day"
    return None


def _without_excluded(record: dict, metric: str, value, excluded: dict[str, str]) -> dict:
    """Take excluded days out of a 7-day total when the daily rows allow it."""
    span = record.get("date_range") or {}
    start = parse_day(span.get("from"))
    inside = [d for d in (start + timedelta(days=n) for n in range(7)) if d.isoformat() in excluded]
    if not inside:
        return envelope.value(value, record["state"] if record["state"] != "sampled" else "estimated")
    daily = {r.get("date"): r.get(metric) for r in record["rows"]
             if r.get("breakdown") == "date"}
    parts = [daily.get(d.isoformat()) for d in inside]
    if all(isinstance(p, (int, float)) for p in parts):
        return envelope.value(number(value - sum(parts)), "estimated",
                              reason=f"excludes {len(inside)} excluded day(s)")
    return envelope.value(value, "estimated",
                          reason="includes excluded day(s); no daily value to remove")


def _metric(record: dict, metric: str, weekly: bool, window_problem: str | None,
            excluded: dict[str, str]) -> dict:
    if metric in (record.get("explicit_none") or []):
        return envelope.value(0)
    value = record["totals"].get(metric)
    if value is None:
        return not_read("the total was not shown")
    if weekly and window_problem:
        return not_read(window_problem)
    if value == 0:
        second = record.get("second_reading") or {}
        confirmed = second.get("totals", {}).get(metric) == 0 and \
            second.get("retrieved_at") != record["retrieved_at"]
        if not confirmed:
            return not_read("zero or missing")
    if weekly:
        return _without_excluded(record, metric, value, excluded)
    if record["state"] == "sampled":
        n = record.get("rows_seen")
        if not n:
            return not_read("sampled without a sample size")
        return envelope.value(value, "sampled", n=n)
    return envelope.value(value, record["state"])


def _failure(record: dict) -> str | None:
    if not record["signed_in"]:
        return "signed out"
    if record["state"] in ("not_read", "unavailable") or record["status"] == "unavailable":
        return "; ".join(record.get("not_read") or []) or f"the read ended as {record['state']}"
    return None


def to_reading(resolved, record: dict, excluded: dict[str, str]) -> dict:
    """The envelope for one checked record."""
    capability = record["capability"]
    source = resolved.contract.source(capability) or {}
    access = source.get("access")
    metrics = METRICS.get(capability, {})
    connected = access == "mcp" or record["method"] == "connector"
    label = "mcp" if connected else "browser"
    caveats = [MCP_CAVEAT if connected else CAVEAT]
    declared = source.get("property") or source.get("site")
    if declared and record.get("property") and record["property"] != declared:
        caveats.append("the property in the record differs from the contract's")
    caveats += [f"not read: {item}" for item in record.get("not_read") or []]
    name = f"{record['console']}: {record['report']}"
    span = record.get("date_range") or {}
    win = ({"from": span["from"], "to": span["to"]}
           if parse_day(span.get("from")) and parse_day(span.get("to")) else None)

    failure = _failure(record)
    if failure:
        summary = {c: not_read(failure) for c in COLUMNS.get(capability, ())}
        return reading(capability, [], source=name, access=label, status="unavailable",
                       reason=failure, window=win, caveats=caveats, summary=summary)

    rows = record["rows"]
    if capability == "links":  # the console's table calls the domain "site"
        rows = [{("domain" if k == "site" else k): v for k, v in row.items()} for row in rows]
    seen, reported = record.get("rows_seen"), record.get("rows_reported")
    truncated = record.get("truncated") is True
    if ROW_CAP in (seen, len(rows)):
        truncated = True
        caveats.append(f"truncated: exactly {ROW_CAP} rows; an absent item may have data")
    elif truncated or (seen is not None and reported is not None and seen < reported):
        truncated = True
        caveats.append(f"truncated: {seen} rows read of {reported}")

    through = parse_day(record.get("data_through"))
    problem = _window_problem(record, through)
    summary = {column: _metric(record, metric, weekly, problem, excluded)
               for metric, (column, weekly) in metrics.items()
               if metric in record["totals"] or metric in (record.get("explicit_none") or [])}
    if capability in DATE_COLUMNS:
        summary[DATE_COLUMNS[capability]] = (envelope.value(through.isoformat()) if through
                                             else not_read("the data date is unknown"))
    if win:
        inside = [d for d in excluded if win["from"] <= d <= win["to"]]
        if inside:
            caveats.append(f"days listed as excluded in this window: {', '.join(sorted(inside))}")
    partial = truncated or record["status"] == "partial" or \
        any(v["state"] == "not_read" for v in summary.values())
    return reading(capability, rows, source=name, access=label, window=win,
                   data_through=through and through.isoformat(), caveats=caveats,
                   summary=summary, status="partial" if partial else "ok")
