"""Shared rules of every collector: readings, 7-day sums, excluded days.

A reading is an envelope whose ``port`` is the capability name. Rules enforced
here:

* A missing number is never zero: it is ``not_read`` or ``unavailable``.
* A 7-day sum needs seven dates; excluded days are left out and the value is
  then ``estimated``.
* Every reading is checked against the envelope schema and
  ``schemas/readings/<capability>.schema.json`` and is redacted before saving.
* Collectors write only below the contract's ``runs_dir``.
"""

from __future__ import annotations

import importlib
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from .. import credentials, envelope
from ..minischema import Problem, errors, load_schema, validate as validate_schema

EXCLUDED_FILE = "excluded-days.json"
ROW_CAP = 1000

# Run-record columns each capability answers in its ``summary`` block.
COLUMNS: dict[str, tuple[str, ...]] = {
    "search_performance": ("google_clicks_7d", "google_impressions_7d", "google_data_date"),
    "search_ai_performance": ("google_ai_clicks_7d", "google_ai_impressions_7d"),
    "index_totals": ("google_indexed", "google_manual_actions", "google_security_issues"),
    "url_inspection": (),  # indexed_sample.<family>
    "sitemaps_status": (),
    "bing_performance": ("bing_clicks_7d", "bing_impressions_7d", "bing_indexed", "bing_data_date"),
    "bing_ai_performance": ("bing_ai_citations_7d",),
    "links": ("linking_domains",),
    "crawler_logs": (),
    "analytics": ("sessions_ai_7d", "sessions_organic_7d"),
    "outcomes": ("sessions_ai_7d", "sessions_organic_7d", "conversions_7d", "conversions_ai_7d",
                 "conversions_organic_7d"),
    "assistant_usage": ("assistant_calls_7d", "assistant_error_share"),
    "ai_panel": ("panel_mention_rate", "panel_n", "panel_version"),
    "algorithm_updates": (),
    "edge_config": (),
    # Third-party estimates: no run-record column, so none can reach a verdict or an alarm.
    "market_links": (),
    "market_keywords": (),
    "market_ranks": (),
    "market_ai": (),
    "market_crawl": (),
    "market_serp": (),
    "market_usage": (),
}


class Unavailable(Exception):
    """A source cannot be read now (exit 3): dependency, credential, quota, feature."""


class BadInput(Exception):
    """The given file or argument cannot be used (exit 2)."""


def require_module(name: str, package: str):
    """Import an optional library, or say how to install it."""
    try:
        return importlib.import_module(name)
    except ImportError:
        raise Unavailable(f"missing dependency, install with: pip install {package}") from None


def parse_day(text: object) -> date | None:
    """An ISO date, or None. Never guesses another format."""
    try:
        return date.fromisoformat(str(text)[:10])
    except ValueError:
        return None


def days(start: date, end: date) -> list[date]:
    return [start + timedelta(days=n) for n in range((end - start).days + 1)]


def window(start: date, end: date) -> dict:
    return {"from": start.isoformat(), "to": end.isoformat()}


def not_read(reason: str) -> dict:
    return envelope.value(None, "not_read", reason=reason)


def number(total: float) -> int | float:
    return int(total) if float(total).is_integer() else round(float(total), 4)


def seven_day_sum(daily: dict[date, float | None], end: date, start: date | None,
                  excluded: dict[str, str], *, require_all: bool = True) -> tuple[dict, list[str]]:
    """Sum of the seven days ending at ``end``; returns (value record, caveats).

    ``require_all`` is False only for a source that omits days without data.
    """
    first = end - timedelta(days=6)
    if start is not None and first < start:
        return not_read(f"window is shorter than 7 days ending {end.isoformat()}"), []
    wanted = days(first, end)
    skipped = [d for d in wanted if d.isoformat() in excluded]
    used = [d for d in wanted if d not in skipped]
    missing = [d for d in used if d not in daily]
    if any(d in daily and daily[d] is None for d in used):
        return not_read("a day in the 7-day window has no value"), []
    if not used or len(missing) == len(used):
        return not_read("no data for any day of the 7-day window"), []
    if missing and require_all:
        return not_read(f"only {len(used) - len(missing)} of {len(used)} days have data"), []
    total = number(sum(daily.get(d, 0) for d in used))
    caveats = [f"7-day sums cover {first.isoformat()} to {end.isoformat()}"]
    if missing:
        caveats.append(f"{len(missing)} day(s) have no row; the source omits days without data")
    if skipped:
        listed = ", ".join(d.isoformat() for d in skipped)
        caveats.append(f"excluded days left out of 7-day sums: {listed}")
        return envelope.value(total, "estimated",
                              reason=f"excludes {len(skipped)} excluded day(s)"), caveats
    return envelope.value(total), caveats


def runs_dir(contract) -> Path:
    path = contract.role_path("runs_dir")
    if path is None:
        raise BadInput("paths.runs_dir is not mapped in the contract")
    return path


def load_excluded(contract) -> list[dict]:
    path = contract.role_path("runs_dir")
    if path is None or not (path / EXCLUDED_FILE).is_file():
        return []
    try:
        data = json.loads((path / EXCLUDED_FILE).read_text(encoding="utf-8"))
        return [{"date": date.fromisoformat(item["date"]).isoformat(),
                 "reason": str(item["reason"]), "added": item.get("added")} for item in data]
    except (ValueError, KeyError, TypeError, AttributeError, OSError):
        raise BadInput(f"{path / EXCLUDED_FILE} is not a list of dated entries with reasons") from None


def excluded_map(contract) -> dict[str, str]:
    return {item["date"]: item["reason"] for item in load_excluded(contract)}


def add_excluded(contract, dates: list[str], reason: str, today: str) -> list[dict]:
    """Append dated entries; a date already listed is not repeated."""
    if not reason.strip():
        raise BadInput("an excluded day needs a reason")
    reason = credentials.redact(reason)
    entries = load_excluded(contract)
    known = {item["date"] for item in entries}
    for text in dates:
        try:
            day = date.fromisoformat(text).isoformat()
        except ValueError:
            raise BadInput(f"not a date (YYYY-MM-DD): {text}") from None
        if day not in known:
            entries.append({"date": day, "reason": reason, "added": today})
            known.add(day)
    folder = runs_dir(contract)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / EXCLUDED_FILE).write_text(json.dumps(entries, indent=2) + "\n", encoding="utf-8")
    return entries


def reading(capability: str, rows: list, *, source: str, access: str, **more) -> dict:
    return envelope.make(capability, rows, source=source, access=access, **more)


def failed(capability: str, reason: str, *, access: str, source: str, state: str = "not_read",
           win: dict | None = None) -> dict:
    """A reading that records a failed read: no rows, every column without a number."""
    reason = credentials.redact(reason)
    summary = {c: envelope.value(None, state, reason=reason) for c in COLUMNS.get(capability, ())}
    return reading(capability, [], source=source, access=access, status="unavailable",
                   reason=reason, window=win, summary=summary)


def validate_reading(env: dict) -> list[Problem]:
    """Envelope rules, the capability's row schema and its summary columns."""
    problems = errors(envelope.validate(env))
    capability = env.get("port")
    if capability not in COLUMNS:
        return problems + [Problem("port", f"not a capability: {capability}", "error")]
    schema = load_schema(f"readings/{capability}")
    for index, row in enumerate(env.get("rows") or []):
        problems += errors(validate_schema(row, schema, f"rows[{index}]"))
    for column in env.get("summary") or {}:
        sample = capability == "url_inspection" and column.startswith("indexed_sample.")
        if column not in COLUMNS[capability] and not sample:
            problems.append(Problem(f"summary.{column}", "not a column of this capability", "error"))
    return problems


def scrub(env: dict) -> dict:
    """The envelope with every known secret removed."""
    return json.loads(credentials.redact(json.dumps(env)))


def utc_today() -> str:
    return datetime.now(timezone.utc).date().isoformat()
