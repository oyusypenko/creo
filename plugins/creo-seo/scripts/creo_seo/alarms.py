"""The alarms of the measure phase.

Each alarm is "open", "clear" or "unknown". A missing or not-read value gives
"unknown": it neither opens nor clears an alarm. Thresholds come from the
effective values of the contract.
"""

from __future__ import annotations

from . import run_record

ALARM_IDS = ("indexed_drop_week", "sitemap_move", "ai_sessions_drop", "conversions_drop",
             "crawler_5xx_share",
             "manual_action", "security_issue", "live_check_failed")
_PASSING = ("pass", "passed", "ok", "warn", "skip", "skipped")


def _number(row: dict | None, column: str) -> float | None:
    text = (row or {}).get(column)
    if text in (None, ""):
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _result(alarm: str, state: str, value=None, threshold=None, detail: str = "") -> dict:
    return {"id": alarm, "state": state, "value": value, "threshold": threshold, "detail": detail}


def _drop(alarm: str, column: str, row: dict, previous: dict | None, threshold: float) -> dict:
    now, before = _number(row, column), _number(previous, column)
    if now is None or before is None or before <= 0:
        return _result(alarm, "unknown", None, threshold,
                       f"{column} needs a value now and a non-zero one in the previous row")
    fall = (before - now) / before
    return _result(alarm, "open" if fall > threshold else "clear", round(fall, 4), threshold,
                   f"{column} {before:g} -> {now:g}")


def _conversions(contract, row: dict, previous: dict | None, threshold: float) -> dict:
    """The funnel's primary step; unknown without an outcomes source."""
    if not run_record.declared(contract, "outcomes"):
        return _result("conversions_drop", "unknown", None, threshold,
                       "the outcomes capability is not declared")
    return _drop("conversions_drop", "conversions_7d", row, previous, threshold)


def _sitemap_move(row: dict, previous: dict | None, threshold: float) -> dict:
    moves = []
    for column in row:
        if column.startswith("listed."):
            now, before = _number(row, column), _number(previous, column)
            if now is not None and before is not None and before > 0:
                moves.append((abs(now - before) / before, column, before, now))
    if not moves:
        return _result("sitemap_move", "unknown", None, threshold,
                       "no listed.<family> count in both this run and the previous row")
    move, column, before, now = max(moves)
    return _result("sitemap_move", "open" if move > threshold else "clear", round(move, 4),
                   threshold, f"{column} {before:g} -> {now:g}")


def _rows_of(readings: dict, *capabilities: str) -> tuple[list[dict], bool] | None:
    """(rows, complete) of the matching readings, or None when nothing was read."""
    found = [env for key, env in readings.items()
             if key.partition(".")[0] in capabilities and env.get("status") != "unavailable"]
    if not found:
        return None
    return ([row for env in found for row in env.get("rows", [])],
            all(env.get("status") == "ok" for env in found))


def _crawler_5xx(readings: dict, threshold: float) -> dict:
    read = _rows_of(readings, "crawler_logs", "crawler_summary")
    total = errors = 0
    for row in read[0] if read else []:
        hits, status = row.get("hits"), row.get("status_class")
        if isinstance(hits, int) and status and row.get("verification") != "failed":
            total += hits
            errors += hits if str(status).startswith("5") else 0
    if not total:
        return _result("crawler_5xx_share", "unknown", None, threshold,
                       "no crawler hits with a status class were read")
    share = errors / total
    state = "open" if share > threshold else "clear" if read[1] else "unknown"
    return _result("crawler_5xx_share", state, round(share, 4), threshold,
                   f"{errors} of {total} bot hits answered 5xx")


def _console_count(alarm: str, column: str, row: dict) -> dict:
    count = _number(row, column)
    if count is None:
        return _result(alarm, "unknown", None, 0, f"{column} was not read")
    return _result(alarm, "open" if count > 0 else "clear", count, 0, f"{column} = {count:g}")


def _live_check(readings: dict) -> dict:
    read = _rows_of(readings, "live_check")
    if read is None or not read[0]:
        return _result("live_check_failed", "unknown", None, 0, "live_check was not read")
    failed = [r.get("check", "?") for r in read[0]
              if str(r.get("status", "")).lower() not in _PASSING]
    state = "open" if failed else "clear" if read[1] else "unknown"
    return _result("live_check_failed", state, len(failed), 0,
                   "failed: " + ", ".join(failed) if failed else f"{len(read[0])} checks passed")


def evaluate(resolved, row: dict, previous: dict | None, readings: dict) -> list[dict]:
    """All alarms, in the order of ALARM_IDS."""
    limits = resolved.effective["alarms"]
    return [
        _drop("indexed_drop_week", "google_indexed", row, previous, limits["indexed_drop_week"]),
        _sitemap_move(row, previous, limits["sitemap_move"]),
        _drop("ai_sessions_drop", "sessions_ai_7d", row, previous, limits["ai_sessions_drop"]),
        _conversions(resolved.contract, row, previous, limits["conversions_drop"]),
        _crawler_5xx(readings, limits["crawler_5xx_share"]),
        _console_count("manual_action", "google_manual_actions", row),
        _console_count("security_issue", "google_security_issues", row),
        _live_check(readings),
    ]
