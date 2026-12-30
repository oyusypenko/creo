"""Bing Webmaster API collector: query, page and traffic statistics.

The URL format and the method names come from Microsoft's documentation; the
response field names beyond Date, Clicks and Impressions, and the indexed count
in the crawl statistics, were not verified against the live API, so every one is
read leniently and a missing field stays null. The API key travels in the query
string, so no message is ever built from a URL without redaction. Requests go
through the guarded fetch layer. Bing AI Performance has no documented API: it
is a file import (collectors/exports.py).
"""

from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

from .. import credentials, envelope
from . import (Unavailable, excluded_map, not_read, parse_day, reading, seven_day_sum, window)

HOST = "ssl.bing.com"
BASE = f"https://{HOST}/webmaster/api.svc/json/"
DEFAULT_ENV = "BING_WEBMASTER_API_KEY"
SOURCE = "bing-webmaster-api"
_DATE = re.compile(r"/Date\((-?\d+)(?:([+-])(\d{2})(\d{2}))?\)/")


def parse_bing_date(raw: object) -> date | None:
    """"/Date(ms)/", "/Date(ms+hhmm)/" or ISO text. With an offset, the calendar
    date at that offset."""
    text = str(raw)
    match = _DATE.match(text)
    if not match:
        return parse_day(text)
    millis, sign, hours, minutes = match.groups()
    offset = timedelta(hours=int(hours or 0), minutes=int(minutes or 0))
    try:
        moment = datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=int(millis))
        return (moment - offset if sign == "-" else moment + offset).date()
    except (ValueError, OverflowError):
        return None


def api_key(source: dict) -> str:
    """The key, from the named variable; a ``*_FILE`` name points to a file with it."""
    name = source.get("credentials_env") or DEFAULT_ENV
    value = credentials.get(name)
    if not value:
        raise Unavailable(f"credential {name} is not set")
    if name.endswith("_FILE"):
        try:
            value = Path(value).expanduser().read_text(encoding="utf-8").strip()
        except (OSError, UnicodeError):
            raise Unavailable(f"cannot read the key file named by {name}") from None
        if not value:
            raise Unavailable(f"the key file named by {name} is empty")
    return value


def request(method: str, site: str, key: str, policy) -> list[dict]:
    """One API call; the answer's ``d`` list."""
    from ..fetch import FetchError, FetchRefused, fetch

    url = f"{BASE}{method}?{urlencode({'siteUrl': site, 'apikey': key})}"
    try:
        answer = fetch(url, policy)
    except (FetchError, FetchRefused) as exc:
        raise Unavailable(_clean(f"Bing {method} failed: {exc}", key)) from None
    if answer.status != 200:
        raise Unavailable(f"Bing {method} answered HTTP {answer.status}")
    try:
        items = json.loads(answer.text()).get("d")
    except (ValueError, AttributeError):
        items = None
    if not isinstance(items, list):
        raise Unavailable(f"Bing {method} did not answer with the expected JSON")
    return [item for item in items if isinstance(item, dict)]


def _clean(text: str, key: str) -> str:
    return credentials.redact(text.replace(key, credentials.REDACTED))


def _number(value) -> float | None:
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _rows(breakdown: str, items: list[dict], start: date, end: date) -> tuple[list[dict], int]:
    rows, dropped = [], 0
    for item in items:
        day = parse_bing_date(item.get("Date"))
        name = item.get("Page") or item.get("Query")
        if day is None or (breakdown != "date" and not name):
            dropped += 1
            continue
        if not start <= day <= end:
            continue
        row = {"breakdown": breakdown, "date": day.isoformat(),
               "clicks": _number(item.get("Clicks")),
               "impressions": _number(item.get("Impressions"))}
        if breakdown != "date":
            row[breakdown] = name
            position = _number(item.get("AvgImpressionPosition"))
            row["position"] = position if position is not None else _number(item.get("Position"))
        rows.append(row)
    return rows, dropped


def build_performance(raw: dict, start: date, end: date, excluded: dict[str, str]) -> dict:
    """``raw``: {"traffic": [...], "query": [...], "page": [...], "crawl": [...] or None}."""
    rows, dropped = _rows("date", raw.get("traffic") or [], start, end)
    daily_rows = list(rows)
    for breakdown in ("query", "page"):
        found, lost = _rows(breakdown, raw.get(breakdown) or [], start, end)
        rows += found
        dropped += lost
    through = max((parse_day(r["date"]) for r in daily_rows), default=None)
    caveats = ["totals come from the daily traffic series, never from query or page rows"]
    if dropped:
        caveats.append(f"{dropped} row(s) without a readable date or name were dropped")
    summary = {}
    for column, field in (("bing_clicks_7d", "clicks"), ("bing_impressions_7d", "impressions")):
        if through is None:
            summary[column] = not_read("the API returned no data")
            continue
        daily = {parse_day(r["date"]): r[field] for r in daily_rows}
        summary[column], notes = seven_day_sum(daily, through, start, excluded)
        caveats += [n for n in notes if n not in caveats]
    summary["bing_data_date"] = (envelope.value(through.isoformat()) if through
                                 else not_read("the API returned no data"))
    summary["bing_indexed"] = _indexed(raw.get("crawl"))
    complete = through is not None and not dropped
    return reading("bing_performance", rows, source=SOURCE, access="api", window=window(start, end),
                   data_through=through and through.isoformat(), caveats=caveats, summary=summary,
                   status="ok" if complete else "partial")


def _indexed(crawl: list[dict] | None) -> dict:
    """The newest InIndex of the crawl statistics, when the answer has one."""
    dated = [(parse_bing_date(i.get("Date")), _number(i.get("InIndex"))) for i in crawl or []]
    dated = sorted((d, v) for d, v in dated if d and v is not None)
    if not dated:
        return not_read("the API answer has no indexed count")
    return envelope.value(int(dated[-1][1]))


def pull(resolved, *, start: date, end: date) -> dict:
    """Request bing_performance and build its reading."""
    from ..fetch import FetchPolicy

    contract = resolved.contract
    source = contract.source("bing_performance") or {}
    site = source.get("site") or source.get("property") or contract.url
    key = api_key(source)
    policy = FetchPolicy.from_contract(contract, [HOST])
    raw = {name: request(method, site, key, policy)
           for name, method in (("traffic", "GetRankAndTrafficStats"), ("query", "GetQueryStats"),
                                ("page", "GetPageStats"))}
    try:
        raw["crawl"] = request("GetCrawlStats", site, key, policy)
    except Unavailable:
        raw["crawl"] = None
    result = build_performance(raw, start, end, excluded_map(contract))
    return json.loads(_clean(json.dumps(result), key))
