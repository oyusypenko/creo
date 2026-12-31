"""The two AI reads of the weekly run: lists for the diagnose step, not alarms.

Google's generative-AI data has no query and no position, so neither list
carries one. Family figures are sums of page rows and are labelled estimated.
"""

from __future__ import annotations

from . import (ESTIMATED, MEASURED, NOT_READ, UNAVAILABLE, declared, estimated, family_id, item,
               known, not_read, result, tidy, windows)

CAPABILITY = "search_ai_performance"
METRICS = ("impressions", "clicks")
LENGTH = 28
MOVERS = 5
LIMITS = ["no query and no position: the source has none", "covers Google's AI features only",
          "history starts in May 2026"]


def _change(now: dict, before: dict) -> dict:
    if known(now) is None or known(before) is None:
        return not_read("one of the two windows was not read")
    state = ESTIMATED if ESTIMATED in (now["state"], before["state"]) else MEASURED
    out = {"value": tidy(now["value"] - before["value"]), "state": state}
    if state == ESTIMATED:
        out["reason"] = "difference of estimated values"
    return out


def _family_sum(window: windows.PageWindow, chosen: list[str], metric: str) -> dict:
    if window.values is None:
        return not_read(window.reason)
    if window.truncated:
        return not_read("the page list is truncated; a family sum would be partial")
    values = [window.values[p].get(metric) for p in chosen if p in window.values]
    if any(v is None for v in values):
        return not_read(f"a page has no {metric} value")
    return estimated(tidy(sum(values)), "sum of page rows, not a total of the source")


def _order(entry: dict) -> tuple:
    changes = [known(entry["change"][m]) for m in METRICS]
    return (changes[0] is None, -(changes[0] or 0), -(changes[1] or 0), entry["family"] or "~")


def _magnitude(entry: dict) -> tuple:
    changes = [known(entry["change"][m]) for m in METRICS]
    return (changes[0] is None, -abs(changes[0] or 0), -abs(changes[1] or 0), entry["page"])


def gaining_losing(contract, pair: windows.Pair, now: windows.PageWindow,
                   before: windows.PageWindow) -> list[dict]:
    """By family first (gainers on top), then the pages that moved most in each."""
    all_pages = sorted(set(now.values or {}) | set(before.values or {}))
    grouped: dict = {}
    for page in all_pages:
        grouped.setdefault(family_id(contract, page), []).append(page)
    evidence = sorted(set(now.evidence) | set(before.evidence))
    families = []
    for name, chosen in grouped.items():
        sides = {side: {m: _family_sum(w, chosen, m) for m in METRICS}
                 for side, w in (("current", now), ("previous", before))}
        movers = []
        for page in chosen:
            values = {side: {m: w.get(page, m) for m in METRICS}
                      for side, w in (("current", now), ("previous", before))}
            change = {m: _change(values["current"][m], values["previous"][m]) for m in METRICS}
            state = NOT_READ if known(change["impressions"]) is None else change["impressions"]["state"]
            movers.append(item(f"ai-move:{page}", state=state, evidence=evidence, family=name,
                               page=page, change=change, **values))
        change = {m: _change(sides["current"][m], sides["previous"][m]) for m in METRICS}
        state = NOT_READ if known(change["impressions"]) is None else ESTIMATED
        families.append(item(f"ai-family:{name or 'none'}", state=state, evidence=evidence,
                             family=name, change=change,
                             pages=sorted(movers, key=_magnitude)[:MOVERS], **sides))
    return sorted(families, key=_order)


def shown_not_clicked(contract, now: windows.PageWindow, minimum: float) -> list[dict]:
    """Pages at or above ``minimum`` AI impressions in the window with zero clicks."""
    out = []
    for page, values in (now.values or {}).items():
        if (values.get("impressions") or 0) >= minimum and values.get("clicks") == 0:
            impressions = now.get(page, "impressions")
            out.append(item(f"ai-zero-click:{page}", state=impressions["state"],
                            evidence=now.evidence, family=family_id(contract, page), page=page,
                            impressions=impressions, clicks=now.get(page, "clicks")))
    return sorted(out, key=lambda e: (-e["impressions"]["value"], e["page"]))


def build(resolved, run_date: str) -> dict:
    contract = resolved.contract
    minimum = resolved.effective["alarms"]["ai_zero_click_min_impressions"]
    empty = {"threshold": minimum, "gaining_losing": [], "shown_not_clicked": [],
             "caveats": list(LIMITS)}
    if not declared(contract, CAPABILITY):
        return result("ai-reads", run_date, state=UNAVAILABLE,
                      reason=f"sources.{CAPABILITY} is not declared", **empty)
    readings = windows.load(contract, CAPABILITY, run_date)
    end = windows.data_date(readings)
    if end is None:
        return result("ai-reads", run_date, state=NOT_READ,
                      reason=f"no stored {CAPABILITY} reading with a data date", **empty)
    pair, now, before = windows.page_pair(contract, readings, METRICS, LENGTH)
    removed = LENGTH - len(pair.current_days)
    totals = {}
    for side, wanted in (("current", pair.current_days), ("previous", pair.previous_days)):
        totals[side] = {m: windows.daily_sum(readings, wanted, m, removed)[0] for m in METRICS}
    caveats = list(LIMITS)
    if now.truncated or before.truncated:
        caveats.append("the page list is partial (truncated): MSR-02")
    both = now.values is not None and before.values is not None
    reason = None if both else (now.reason or before.reason)
    return result(
        "ai-reads", run_date, state=ESTIMATED if both else NOT_READ, reason=reason,
        windows=pair.describe(), totals=totals, threshold=minimum, caveats=caveats,
        gaining_losing=gaining_losing(contract, pair, now, before) if both else [],
        gaining_losing_state=ESTIMATED if both else NOT_READ,
        shown_not_clicked=shown_not_clicked(contract, now, minimum),
        shown_not_clicked_state=NOT_READ if now.values is None else
        ESTIMATED if (now.truncated or removed) else MEASURED)
