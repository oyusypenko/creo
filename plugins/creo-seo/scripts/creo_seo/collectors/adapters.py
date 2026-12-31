"""Readings that come from a project adapter command or the statistics panel.

The adapter answers for a port; the reading is labelled with the capability.
A summary column is filled only for a window of exactly seven days; a missing
or suppressed cell is ``not_read``, never zero.
"""

from __future__ import annotations

import importlib
from datetime import date

from .. import envelope
from . import COLUMNS, Unavailable, market, not_read, parse_day, reading, window

PORTS = {"crawler_logs": "crawler_summary", "outcomes": "outcomes",
         "assistant_usage": "assistant_usage"}
REPORTS = {"analytics": "funnel", "outcomes": "funnel", "assistant_usage": "assistant",
           "crawler_logs": "crawlers"}
CHANNELS = {"ai": "ai_assistant", "organic": "organic_search"}


def _total(rows: list[dict], field: str | None, channel: str | None = None) -> dict:
    """Sum one field over the rows of one channel (all rows when None)."""
    if not field:
        return not_read("no funnel is declared")
    chosen = [r for r in rows if channel is None or r.get("channel") == channel]
    if not chosen:
        return not_read(f"no row for channel {channel}" if channel else "no rows")
    cells = [r.get(field) for r in chosen]
    if "suppressed" in cells:
        return not_read("suppressed cell(s)")
    if any(not isinstance(c, (int, float)) or isinstance(c, bool) for c in cells):
        return not_read(f"missing {field} value(s)")
    return envelope.value(sum(cells))


def summarize(capability: str, rows: list[dict], start: date, end: date,
              primary: str | None) -> dict[str, dict]:
    """The run-record columns this capability can answer from adapter rows."""
    if capability == "analytics":
        summary = {f"sessions_{k}_7d": _total(rows, "sessions", c) for k, c in CHANNELS.items()}
    elif capability == "outcomes":
        summary = {f"sessions_{k}_7d": _total(rows, "sessions", c) for k, c in CHANNELS.items()}
        summary["conversions_7d"] = _total(rows, primary)
        summary.update({f"conversions_{k}_7d": _total(rows, primary, c)
                        for k, c in CHANNELS.items()})
    elif capability == "assistant_usage":
        inside = [r for r in rows if start <= (parse_day(r.get("day")) or date.min) <= end]
        calls, errors = _total(inside, "calls"), _total(inside, "errors")
        share = not_read("calls or errors are not available")
        if calls["value"] and errors["value"] is not None:
            share = envelope.value(round(errors["value"] / calls["value"], 4))
        summary = {"assistant_calls_7d": calls, "assistant_error_share": share}
    else:
        return {}
    if (end - start).days != 6:
        return {column: not_read("window is not 7 days") for column in summary}
    return summary


def _finish(resolved, capability: str, env: dict, start: date, end: date, access: str) -> dict:
    given = env.get("summary") if access == "stats" else None
    env = {**env, "port": capability, "access": access}
    env["window"] = env.get("window") or window(start, end)
    primary = (resolved.contract.funnel or {}).get("primary")
    if env["status"] == "unavailable":
        summary = {c: not_read(env.get("reason") or "unavailable")
                   for c in summarize(capability, [], start, end, primary)}
    elif given:  # the statistics reader knows about untracked and suppressed cells
        summary = {c: v for c, v in given.items() if c in COLUMNS[capability]}
    else:
        covered = env.get("data_through")
        summary = summarize(capability, env["rows"], start, end, primary)
        if covered and covered < end.isoformat():
            summary = {c: not_read(f"data ends {covered}, before the window's last day")
                       for c in summary}
    env["summary"] = summary
    return env


def _market(contract, capability: str, start: date, end: date) -> dict:
    """The project's script reads the service and prints the record envelope."""
    command = contract.adapter(capability)
    if not command:
        raise Unavailable(f"adapters.{capability} is not declared")
    env = envelope.run_adapter(command, capability, ["--from", start.isoformat(), "--to",
                                                     end.isoformat()], cwd=contract.root)
    return market.from_envelope(contract, env, capability)


def run_command(resolved, capability: str, *, start: date, end: date) -> dict:
    """Run the adapter of this capability's port over the window."""
    contract = resolved.contract
    if capability.startswith("market_"):
        return _market(contract, capability, start, end)
    port = PORTS.get(capability)
    command = contract.adapter(port) if port else None
    note = []
    if capability == "analytics":
        command, port = contract.data.get("adapters", {}).get("analytics"), "analytics"
        if not command:
            command, port = contract.adapter("outcomes"), "outcomes"
            note = ["sessions taken from adapters.outcomes (there is no analytics port)"]
    if not command:
        raise Unavailable(f"no adapter is declared for {capability}"
                          + (f" (adapters.{PORTS[capability]})" if capability in PORTS else ""))
    args = ["--from", start.isoformat(), "--to", end.isoformat()]
    try:
        env = envelope.run_adapter(command, port, args, cwd=contract.root)
    except envelope.AdapterError as exc:
        raise Unavailable(str(exc)) from None
    env = _finish(resolved, capability, env, start, end, "command")
    env["caveats"] = list(env.get("caveats") or []) + note
    return env


def _from_report(capability: str, answer: dict) -> dict:
    """Accept an envelope, or the panel's {"columns", "rows", "meta"} document."""
    if "port" in answer:
        return answer
    rows = answer.get("rows") or []
    columns = answer.get("columns")
    if columns:
        rows = [dict(zip(columns, r)) if isinstance(r, list) else r for r in rows]
    meta = answer.get("meta") or {}
    return reading(capability, rows, source="statistics panel", access="stats",
                   data_through=meta.get("data_through"))


def run_stats(resolved, capability: str, *, start: date, end: date) -> dict:
    """Read the statistics panel through creo_seo.stats.reader."""
    try:
        reader = importlib.import_module("creo_seo.stats.reader")
    except ImportError:
        raise Unavailable("the statistics reader (creo_seo.stats.reader) is not available") from None
    if capability not in REPORTS:
        raise Unavailable(f"the statistics panel has no report for {capability}")
    try:
        answer = reader.read_report(resolved, REPORTS[capability], window(start, end))
    except Exception as exc:
        raise Unavailable(f"statistics read failed: {type(exc).__name__}: {exc}") from None
    if not isinstance(answer, dict):
        raise Unavailable("the statistics reader did not return a document")
    return _finish(resolved, capability, _from_report(capability, answer), start, end, "stats")
