"""The optional daily check: read, compare, print. It never changes or schedules anything.

The rules are the "immediate alert" table of docs/SEO-GEO-PLAN.md, section
"The conversion model starts from the product's own outcomes". Rules that
need page fetches or search data are listed as ``not_checked`` so that a
quiet result is not read as covering them. A value that cannot be read gives
``unknown``, never ``clear``.
"""

from __future__ import annotations

from datetime import date, timedelta
from statistics import mean, median, stdev

from ..resolver import Resolved
from . import conformance, reader

DROP = 0.30              # conversions this far below the baseline
MIN_EXPECTED = 10        # no alarm on smaller expected numbers
BASELINE_WINDOWS = 8     # earlier 7-day windows
EMPTY_ATTRIBUTION = 0.20
GAP_FACTOR = 3           # "no sessions for three times the normal gap"
MIN_ACTIVE_DAYS = 7      # history needed before a normal gap means anything
STALE_DAYS = 3
_CHANNELS = ("organic_search", "ai_assistant")
_NOT_CHECKED = {
    "money_page_not_indexable": "needs page fetches and URL inspection: use `site` and the weekly run",
    "site_technical_change": "robots, sitemap and title changes need page fetches: use `site`",
    "non_brand_clicks_down": "needs branded and non-brand search data from the weekly run",
}


def _finding(rule: str, state: str, detail: str, value=None, threshold=None) -> dict:
    return {"id": rule, "state": state, "detail": detail, "value": value, "threshold": threshold}


def _threshold(resolved: Resolved, key: str, default: float) -> float:
    return resolved.effective.get("alarms", {}).get(key, default)


def _column(resolved: Resolved) -> str | None:
    funnel = resolved.contract.funnel
    if not funnel:
        return None
    return "sessions" if funnel["primary"] == "visit" else funnel["primary"]


def _read(resolved: Resolved, window: dict, by: list[str], grain: str) -> tuple[list[dict] | None, str]:
    reply = reader.read_report(resolved, "funnel", window, by=by, grain=grain)
    if reply["status"] == "unavailable":
        return None, reply["reason"]
    if reply["data_through"] and reply["data_through"] < window["to"]:
        return None, f"data only through {reply['data_through']}"
    if not reply["rows"]:
        return None, "the report has no rows"
    return reply["rows"], ""


def _bounds(rows: list[dict], column: str, channels: tuple[str, ...], floor: int
            ) -> tuple[int, int] | None:
    """Lowest and highest possible sum; a suppressed cell is 1 to floor - 1."""
    low = high = 0
    for row in rows:
        if "channel" not in row:
            return None
        if row["channel"] not in channels:
            continue
        cell = row.get(column)
        if cell == conformance.SUPPRESSED:
            low, high = low + 1, high + floor - 1
        elif cell is None:
            return None
        else:
            low, high = low + cell, high + cell
    return low, high


def _drop_rule(rule: str, resolved: Resolved, weeks: list, column: str,
               channels: tuple[str, ...], threshold: float, floor: int) -> dict:
    """Latest 7 days against the 8 windows before, on the cautious side of suppression."""
    values = []
    for rows, reason in weeks:
        bounds = _bounds(rows, column, channels, floor) if rows is not None else None
        if bounds is None:
            return _finding(rule, "unknown", reason or f"{column} is not available by channel")
        values.append(bounds)
    current, base = values[0][1], [low for low, _ in values[1:]]
    expected, spread = mean(base), stdev(base)
    if expected < MIN_EXPECTED:
        return _finding(rule, "clear", f"only {expected:.1f} expected in 7 days; the rule needs "
                                       f"{MIN_EXPECTED}", current, threshold)
    low = current < (1 - threshold) * expected and current < expected - 2 * spread
    detail = (f"7-day {column} {current} against a baseline of {expected:.1f} "
              f"(standard deviation {spread:.1f})")
    return _finding(rule, "open" if low else "clear", detail, current, threshold)


def _gap_rule(rows: list[dict], column: str, days: list[str]) -> tuple[str, str]:
    """(state, detail) for "nothing for three times the normal gap"."""
    seen = {row.get("period"): row.get(column) for row in rows}
    if any(day in seen and seen[day] is None for day in days):
        return "unknown", f"{column} is not collected on some days"
    active = [i for i, day in enumerate(days) if seen.get(day)]
    if len(active) < MIN_ACTIVE_DAYS:
        return "unknown", f"{column}: under {MIN_ACTIVE_DAYS} days with a value, no normal gap"
    normal = median(b - a for a, b in zip(active, active[1:]))
    quiet = len(days) - 1 - active[-1]
    state = "open" if quiet >= GAP_FACTOR * normal else "clear"
    return state, f"no {column} for {quiet} day(s); normal gap {normal:g}"


def _tracking(resolved: Resolved, today: date, column: str | None, health: dict | None) -> list[dict]:
    end = today - timedelta(days=1)
    start = end - timedelta(days=(BASELINE_WINDOWS * 7))
    window = {"from": start.isoformat(), "to": end.isoformat()}
    reply = reader.read_report(resolved, "funnel", window, by=[], grain="day")
    out = []
    if reply["status"] == "unavailable":
        out.append(_finding("tracking_broken", "unknown", reply["reason"]))
    else:
        through = reply["data_through"]
        if through and (today - date.fromisoformat(through)).days > STALE_DAYS:
            out.append(_finding("tracking_broken", "open", f"data only through {through}", through,
                                STALE_DAYS))
        last = min(end, date.fromisoformat(through)) if through else end
        days = [(start + timedelta(days=i)).isoformat() for i in range((last - start).days + 1)]
        for name in dict.fromkeys(c for c in ("sessions", column) if c):
            state, detail = _gap_rule(reply["rows"], name, days)
            out.append(_finding("tracking_broken", state, detail, name, GAP_FACTOR))
    for source in (health or {}).get("sources", []):
        if source["status"] in ("error", "stale"):
            out.append(_finding("tracking_broken", "open", f"source {source['id']} is {source['status']}",
                                source["status"]))
    return out


def _attribution(health: dict | None) -> dict:
    ratio = (health or {}).get("coverage", {}).get("signups_with_first_touch", {})
    top, bottom = ratio.get("numerator"), ratio.get("denominator")
    if not (conformance.is_count(top) and conformance.is_count(bottom) and bottom):
        return _finding("attribution_empty", "unknown", "health gives no first-touch coverage counts")
    share = (bottom - top) / bottom
    state = "open" if share > EMPTY_ATTRIBUTION else "clear"
    return _finding("attribution_empty", state, f"{bottom - top} of {bottom} sign-ups have no "
                    "first-touch channel", round(share, 4), EMPTY_ATTRIBUTION)


def _crawlers(resolved: Resolved, today: date) -> dict:
    threshold = _threshold(resolved, "crawler_5xx_share", 0.01)
    reply = reader.read_report(resolved, "crawlers", reader.default_window(today.isoformat()))
    if reply["status"] == "unavailable":
        return _finding("crawler_5xx_share", "unknown", reply["reason"], threshold=threshold)
    hits = [(str(r.get("status_class", "")), r.get("hits")) for r in reply["rows"]]
    if not hits or not all(conformance.is_count(n) and c for c, n in hits):
        return _finding("crawler_5xx_share", "unknown", "no bot hits with status classes",
                        threshold=threshold)
    total = sum(n for _, n in hits)
    failed = sum(n for c, n in hits if c.startswith("5"))
    share = failed / total if total else 0.0
    return _finding("crawler_5xx_share", "open" if share > threshold else "clear",
                    f"{failed} of {total} bot hits answered 5xx", round(share, 4), threshold)


def _floor(resolved: Resolved) -> int:
    """The product's own minimum group size, else the default."""
    try:
        meta = reader.endpoint_for(resolved).document("meta")
        found = meta.get("min_group")
        return found if conformance.is_count(found) and found else conformance.DEFAULT_MIN_GROUP
    except reader.ReaderUnavailable:
        return conformance.DEFAULT_MIN_GROUP


def _funnel_only(resolved: Resolved) -> str | None:
    """Why the crawler rule cannot run: with a command adapter as the only
    outcome source and no crawler_summary adapter, nothing serves that report,
    and the funnel adapter is not asked for it."""
    try:
        access = reader._access(resolved, "funnel")
    except reader.ReaderUnavailable:
        return None
    if access == "command" and not resolved.contract.adapter("crawler_summary"):
        return ("needs the crawlers report: the outcomes adapter serves only the funnel and "
                "adapters.crawler_summary is not declared")
    return None


def run(resolved: Resolved, today: str | None = None) -> dict:
    """``{"today", "alerts": [...]}``; each alert is open, clear, unknown or not_checked."""
    window = reader.default_window(today)
    now = date.fromisoformat(window["to"]) + timedelta(days=1)
    column = _column(resolved)
    try:
        health = reader.read_health(resolved)
    except reader.ReaderUnavailable:
        health = None
    alerts = _tracking(resolved, now, column, health)
    alerts.append(_attribution(health))
    weeks = []
    for index in range(BASELINE_WINDOWS + 1):
        span = reader.default_window((now - timedelta(days=7 * index)).isoformat())
        weeks.append(_read(resolved, span, ["channel"], "month"))
    floor = _floor(resolved)
    if column:
        alerts.append(_drop_rule("conversions_down", resolved, weeks, column, _CHANNELS,
                                 _threshold(resolved, "conversions_drop", DROP), floor))
    else:
        alerts.append(_finding("conversions_down", "unknown", "the contract has no [funnel]"))
    alerts.append(_drop_rule("ai_sessions_drop", resolved, weeks, "sessions", ("ai_assistant",),
                             _threshold(resolved, "ai_sessions_drop", DROP), floor))
    missing = _funnel_only(resolved)
    alerts.append(_finding("crawler_5xx_share", "not_checked", missing) if missing
                  else _crawlers(resolved, now))
    alerts += [_finding(rule, "not_checked", why) for rule, why in _NOT_CHECKED.items()]
    return {"today": now.isoformat(), "alerts": alerts}
