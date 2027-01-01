"""The loss check: is the drop real, what lost, which of the six steps broke.

Steps in order: fetchable, allowed, crawled, kept, shown, clicked. The first
four are the fetch, permission, crawl and quality losses. A step a script
cannot answer from stored data says "needs a console read"; it is never
reported as fine because nothing was read.
"""

from __future__ import annotations

from datetime import date, timedelta

from .. import ledgers, run_record, runstore, verdict
from ..collectors import excluded_map, parse_day
from . import (ESTIMATED, NOT_READ, declared, family_id, item, known, not_read, result, windows)

LENGTHS = (7, 28)
UPDATE_WAIT = 7
FOUND, CLEAR, CONSOLE = "loss_found", "no_loss_seen", "needs a console read"
STEPS = (("fetchable", "fetch"), ("allowed", "permission"), ("crawled", "crawl"),
         ("kept", "quality"), ("shown", "shown"), ("clicked", "clicked"))
CATALOG_STEPS = {
    "fetchable": ("CRW-01", "CRW-05", "CRW-06", "CRW-07", "CRW-08", "IDX-03", "IDX-08", "PRV-02"),
    "allowed": ("CRW-02", "CRW-03", "CRW-04", "IDX-02", "IDX-06", "LCH-01"),
    "crawled": ("IDX-04", "IDX-05", "IDX-07", "IDX-10"),
    "kept": ("IDX-01", "IDX-09", "CNT-01", "CNT-02", "CNT-03", "CNT-04", "CNT-05", "CNT-07"),
}
DAILY_LAG = 3
SERIES = (  # source, capability, metrics
    ("google", "search_performance", ("impressions", "clicks")),
    ("bing", "bing_performance", ("impressions", "clicks")),
    ("google_ai", "search_ai_performance", ("impressions", "clicks")),
    ("bing_ai", "bing_ai_performance", ("citations",)),
)


def _relative(now: dict, before: dict) -> float | None:
    if known(now) is None or not known(before):
        return None
    return round((now["value"] - before["value"]) / before["value"], 4)


def _weekly_swing(readings, end: date, metric: str) -> float | None:
    """The normal weekly swing before the current week, from stored daily rows."""
    values = []
    for week in range(12, 0, -1):
        last = end - timedelta(weeks=week)
        record, _ = windows.daily_sum(readings, [last - timedelta(days=n) for n in range(7)], metric)
        if known(record) is not None:
            values.append(record["value"])
    return verdict.swing(values)


def _comparison(contract, readings, end: date, length: int, metric: str) -> dict:
    pair = windows.pair(contract, end, length)
    removed = length - len(pair.current_days)
    now, used = windows.daily_sum(readings, pair.current_days, metric, removed)
    before, used_before = windows.daily_sum(readings, pair.previous_days, metric, removed)
    return {"windows": pair.describe(), "current": now, "previous": before,
            "relative_change": _relative(now, before),
            "evidence": sorted(set(used + used_before))}


def _since_length(end: date, since: date | None) -> int | None:
    return (end - since).days + 1 if since and since <= end else None


def sources(contract, run_date: str, today: date, since: date | None) -> list[dict]:
    """Each declared source: its lag and its comparisons."""
    out = []
    for name, capability, metrics in SERIES:
        if not declared(contract, capability):
            continue
        readings = windows.load(contract, capability, run_date)
        end = windows.data_date(readings)
        if end is None:
            out.append(item(f"loss-source:{name}", state=NOT_READ, evidence=None, source=name,
                            reason=f"no stored {capability} reading", metrics={}))
            continue
        # Totals may be a day or two newer than the daily rows the windows are summed from.
        daily = windows.data_date([r for r in readings
                                   if any(x.get("breakdown") == "date" for x in r.rows)])
        if daily and daily < end and (end - daily).days <= DAILY_LAG:
            end = daily
        lengths = list(LENGTHS)
        extra = _since_length(end, since)
        if extra and extra not in lengths:
            lengths.append(extra)
        compared = {}
        for metric in metrics:
            compared[metric] = {str(n): _comparison(contract, readings, end, n, metric)
                                for n in lengths}
            compared[metric]["weekly_swing"] = _weekly_swing(readings, end, metric)
        read = any(c.get("relative_change") is not None
                   for by in compared.values() for c in by.values() if isinstance(c, dict))
        out.append(item(f"loss-source:{name}", state=ESTIMATED if read else NOT_READ,
                        evidence=readings[0].ref, source=name,
                        data_date=end.isoformat(), lag_days=(today - end).days, metrics=compared))
    return out + _outcome_sources(contract, run_date, since)


def _outcome_sources(contract, run_date: str, since: date | None) -> list[dict]:
    """AI and organic sessions and primary conversions, from whole outcomes readings."""
    capability = next((c for c in ("outcomes", "analytics") if declared(contract, c)), None)
    if not capability:
        return []
    readings = windows.load(contract, capability, run_date)
    end = windows.data_date(readings)
    primary = (contract.funnel or {}).get("primary")
    wanted = {"sessions_ai": ("ai_assistant", "sessions"),
              "sessions_organic": ("organic_search", "sessions")}
    if primary and capability == "outcomes":
        wanted["conversions"] = (None, primary)
    if end is None:
        return [item(f"loss-source:{capability}", state=NOT_READ, evidence=None, source=capability,
                     reason=f"no stored {capability} reading", metrics={})]
    compared: dict = {name: {} for name in wanted}
    lengths = list(LENGTHS)
    extra = _since_length(end, since)
    if extra and extra not in lengths:
        lengths.append(extra)
    for length in lengths:
        pair = windows.pair(contract, end, length)
        sides = [windows.outcome_rows(readings, *w) for w in (pair.current, pair.previous)]
        for name, (channel, column) in wanted.items():
            values = []
            for rows, _ in sides:
                if rows is None:
                    values.append(not_read("the stored readings do not tile the window"))
                else:
                    values.append(windows.cells([r for r in rows if channel is None
                                                 or r.get("channel") == channel], column))
            compared[name][str(length)] = {
                "windows": pair.describe(), "current": values[0], "previous": values[1],
                "relative_change": _relative(*values),
                "evidence": sorted(set(sides[0][1] + sides[1][1]))}
    read = any(c["relative_change"] is not None for by in compared.values() for c in by.values())
    return [item(f"loss-source:{capability}", state=ESTIMATED if read else NOT_READ,
                 evidence=readings[0].ref,
                 source=capability, data_date=end.isoformat(), metrics=compared)]


def families(contract, run_date: str, since: date | None) -> list[dict]:
    """Google search clicks and impressions by family, biggest click loss first."""
    readings = windows.load(contract, "search_performance", run_date)
    end = windows.data_date(readings)
    if end is None:
        return []
    length = _since_length(end, since) or 28
    sides = windows.page_pair(contract, readings, ("impressions", "clicks"), length)[1:]
    out = []
    for name in [f.id for f in contract.families] + [None]:
        values = []
        for side in sides:
            record = {}
            for metric in ("impressions", "clicks"):
                if side.values is None:
                    record[metric] = not_read(side.reason)
                elif side.truncated:
                    record[metric] = not_read("the page list is truncated")
                else:
                    found = [v[metric] for u, v in side.values.items()
                             if family_id(contract, u) == name]
                    record[metric] = not_read(f"a page has no {metric}") if None in found else \
                        {"value": sum(found), "state": ESTIMATED,
                         "reason": "sum of page rows, not a total of the source"}
            values.append(record)
        change = {m: _relative(values[0][m], values[1][m]) for m in ("impressions", "clicks")}
        out.append(item(f"loss-family:{name or 'none'}",
                        state=NOT_READ if change["clicks"] is None else ESTIMATED,
                        evidence=sorted(set(sides[0].evidence + sides[1].evidence)), family=name,
                        window_days=length, current=values[0], previous=values[1],
                        relative_change=change))
    return sorted(out, key=lambda e: (e["relative_change"]["clicks"] is None,
                                      e["relative_change"]["clicks"] or 0))


def ranking_updates(contract, run_date: str) -> tuple[list[dict] | None, str | None]:
    """Ranking updates of the newest stored reading; None when none was read.

    The status feed reading has no window, so it is read directly.
    """
    rows, ref = _latest_rows(contract, "algorithm_updates", run_date)
    return (None if rows is None else [r for r in rows if r.get("kind") == "ranking"]), ref


def too_early(contract, run_date: str, today: date, end: date | None) -> list[dict]:
    """Reasons it is too early to judge: held changes and recent ranking updates."""
    out = []
    for change in ledgers.current(ledgers.path(contract, "changes")).values():
        if change.get("verdict") is not None or change.get("state") == "withdrawn":
            continue
        unshipped = not change.get("live") or str(change["live"]) > today.isoformat()
        if unshipped or str(change.get("hold_until") or "") > today.isoformat():
            until = "it is live" if unshipped else change["hold_until"]
            out.append(item(f"too-early:{change['id']}", state="measured", family=change["family"],
                            evidence="changes ledger",
                            reason=f"{change['id']} holds {change['family']} until "
                                   f"{until}"))
    updates, ref = ranking_updates(contract, run_date)
    for update in updates or []:
        ended = parse_day(update.get("end"))
        if ended is None or (end and ended + timedelta(days=UPDATE_WAIT) > end
                             and parse_day(update["start"]) <= end):
            out.append(item(f"too-early:update:{update['start']}", state="measured",
                            catalog_id="MSR-04", evidence=ref,
                            reason=f"{update['name']} ({'still open' if ended is None else 'ended ' + update['end']}): "
                                   f"wait {UPDATE_WAIT} days after it ends"))
    return out


def timeline(contract, run_date: str, first: date, today: date) -> tuple[list[dict], list[str]]:
    """Ranking updates, changes, annotations and excluded days, oldest first."""
    events, gaps = [], []

    def add(start: str, kind: str, label: str, evidence: str, end: str | None = None) -> None:
        day, last = parse_day(start), parse_day(end) if end else None
        if day and day <= today and (last or day) >= first:
            events.append(item(f"event:{kind}:{day.isoformat()}:{len(events)}", state="measured",
                               evidence=evidence, date=day.isoformat(), end=end, type=kind,
                               label=label))

    updates, ref = ranking_updates(contract, run_date)
    if updates is None:
        gaps.append("ranking updates were not read: run data pull algorithm_updates")
    for update in updates or []:
        add(update["start"], "algorithm_update", update["name"], ref, update.get("end"))
    for change in ledgers.current(ledgers.path(contract, "changes")).values():
        add(change.get("live") or change.get("opened"), "seo_change",
            f"{change['id']} {change.get('family')}: {change.get('statement')}", "changes ledger")
    document, ref = windows.panel_document(contract, "annotations", run_date)
    if document is None:
        gaps.append("annotations (deploys, releases) were not stored as panel/annotations.json")
    for note in (document or {}).get("annotations", []):
        add(str(note.get("at", "")), note.get("type", "annotation"), note.get("label", ""), ref,
            str(note["end"])[:10] if note.get("end") else None)
    for day, reason in excluded_map(contract).items():
        add(day, "excluded_day", reason, "excluded-days.json")
    return sorted(events, key=lambda e: (e["date"], e["type"])), gaps


# -- the six steps ------------------------------------------------------------

def _latest_rows(contract, capability: str, run_date: str) -> tuple[list[dict] | None, str | None]:
    for day in windows.run_dates(contract, run_date):
        env = runstore.load_reading(contract, day, capability)
        if env and env.get("status") != "unavailable":
            return env.get("rows") or [], f"{day}/readings/{capability}.json"
    return None, None


def _check_findings(contract, run_date: str) -> list[tuple[dict, str]]:
    """Findings of the newest run that has stored site checks."""
    for day in windows.run_dates(contract, run_date):
        folder = runstore.run_dir(contract, day) / "checks"
        found, seen = [], set()
        for path in sorted(folder.glob("*.json")) if folder.is_dir() else []:
            if path.name == "market.json":  # third-party estimates explain no loss
                continue
            document = runstore.load_json(contract, day, f"checks/{path.name}")
            for finding in (document or {}).get("findings", []):
                key = (finding.get("id"), finding.get("evidence"))
                if key not in seen:  # a family file and the merged file repeat each other
                    seen.add(key)
                    found.append((finding, f"{day}/checks/{path.name}"))
        if found:
            return found
    return []


class Evidence:
    """What each step could look at, and what it found."""

    def __init__(self):
        self.looked: list[str] = []
        self.found: list[dict] = []
        self.observed: list[dict] = []

    def look(self, ref: str | None) -> None:
        if ref and ref not in self.looked:
            self.looked.append(ref)

    def add(self, message: str, ref: str, catalog_id: str | None = None,
            state: str = "measured") -> None:
        self.look(ref)
        self.found.append({"message": message, "evidence": ref, "catalog_id": catalog_id,
                           "state": state})


def _inspection(contract, run_date: str, steps: dict) -> None:
    rows, ref = _latest_rows(contract, "url_inspection", run_date)
    rows = [r for r in rows or [] if not r.get("error")]
    if not rows:
        return
    checks = (
        ("fetchable", lambda r: r.get("page_fetch_state") not in (None, "SUCCESSFUL",
                                                                  "PAGE_FETCH_STATE_UNSPECIFIED"),
         "sampled URLs the search engine could not fetch", "IDX-03"),
        ("allowed", lambda r: r.get("robots_txt_state") == "DISALLOWED"
         or str(r.get("indexing_state")).startswith("BLOCKED"),
         "sampled URLs blocked by robots.txt or noindex", "IDX-02"),
        ("crawled", lambda r: str(r.get("coverage_state", "")).startswith("Discovered"),
         "sampled URLs discovered and not crawled", None),
        ("kept", lambda r: str(r.get("coverage_state", "")).startswith("Crawled -"),
         "sampled URLs crawled and not indexed", "IDX-01"),
    )
    for step, test, message, catalog_id in checks:
        steps[step].look(ref)
        hit = [r for r in rows if test(r)]
        if hit:
            steps[step].add(f"{len(hit)} of {len(rows)} {message}, for example {hit[0]['url']}",
                            ref, catalog_id, "sampled")


REASONS = (("fetchable", ("server error", "5xx", "404", "redirect error", "401", "403")),
           ("allowed", ("noindex", "robots")),
           ("crawled", ("discovered",)),
           ("kept", ("crawled", "duplicate", "soft 404")))


def _index_reasons(contract, run_date: str, steps: dict) -> None:
    """Page indexing reasons: shown with their step; a standing count is not a loss."""
    rows, ref = _latest_rows(contract, "index_totals", run_date)
    for row in rows or []:
        if row.get("breakdown") != "reason" or not row.get("pages"):
            continue
        reason = str(row.get("reason", "")).lower()
        step = next((s for s, words in REASONS if any(w in reason for w in words)), None)
        if step:
            steps[step].observed.append({"reason": row.get("reason"), "pages": row["pages"],
                                         "evidence": ref})


def _other_readings(contract, run_date: str, steps: dict) -> None:
    rows, ref = _latest_rows(contract, "live_check", run_date)
    if rows:
        steps["fetchable"].look(ref)
        for row in rows:
            if str(row.get("status", "")).lower() in ("fail", "failed", "error"):
                steps["fetchable"].add(f"live check failed: {row.get('check')}", ref)
    rows, ref = _latest_rows(contract, "crawler_logs", run_date)
    if rows:
        steps["fetchable"].look(ref)
        errors = sum(r["hits"] for r in rows if isinstance(r.get("hits"), int)
                     and str(r.get("status_class", "")).startswith("5")
                     and r.get("verification") != "failed")
        if errors:
            steps["fetchable"].add(f"{errors} crawler requests answered 5xx", ref, "CRW-05")
    rows, ref = _latest_rows(contract, "sitemaps_status", run_date)
    if rows:
        for row in rows:
            if row.get("errors"):
                steps["crawled"].add(f"sitemap with errors: {row['sitemap']}", ref, "IDX-05")


def _index_history(contract, run_date: str, steps: dict) -> None:
    """Falls of the index totals and sampled shares in the run record."""
    path = contract.role_path("run_record")
    if path is None or not path.is_file():
        return
    rows = [r for r in run_record.read(path) if r.get("run_date", "") <= run_date]
    ref = "run record"
    columns = ["google_indexed"] + [f"indexed_sample.{f.id}" for f in contract.families]
    for column in columns:
        values = [(r["run_date"], float(r[column])) for r in rows if r.get(column)]
        if len(values) < 2:
            continue
        steps["kept"].look(ref)
        (first_day, first), (last_day, last) = values[-min(len(values), 5)], values[-1]
        if last < first:
            steps["kept"].add(f"{column} fell from {first:g} ({first_day}) to {last:g} ({last_day})",
                              ref, "IDX-01")


def steps_check(contract, run_date: str, lost: list[dict], source_rows: list[dict]) -> list[dict]:
    steps = {name: Evidence() for name, _ in STEPS}
    _inspection(contract, run_date, steps)
    _other_readings(contract, run_date, steps)
    _index_reasons(contract, run_date, steps)
    _index_history(contract, run_date, steps)
    for finding, ref in _check_findings(contract, run_date):
        for step, ids in CATALOG_STEPS.items():
            if finding.get("catalog_id") in ids:
                steps[step].look(ref)
                if finding.get("level") in ("fail", "warn"):
                    steps[step].add(str(finding.get("message")), ref, finding["catalog_id"])
    for step, metric in (("shown", "impressions"), ("clicked", "clicks")):
        for source in source_rows:
            for name, by in source.get("metrics", {}).items():
                compared = by.get("28") or {}
                if name != metric or compared.get("relative_change") is None:
                    continue
                ref = ", ".join(compared["evidence"])
                steps[step].look(ref)
                if compared["relative_change"] < 0:
                    steps[step].add(f"{source['source']} {metric} {compared['relative_change']:+.0%} "
                                    "over 28 days", ref, state=ESTIMATED)
        for family in lost:
            move = family["relative_change"][metric]
            if move is not None and move < 0:
                steps[step].add(f"family {family['family'] or 'none'}: Google {metric} {move:+.0%}",
                                ", ".join(family["evidence"]), state=ESTIMATED)
    out = []
    for name, kind in STEPS:
        seen = steps[name]
        status = FOUND if seen.found else CLEAR if seen.looked else CONSOLE
        state = seen.found[0]["state"] if seen.found else "measured" if seen.looked else NOT_READ
        out.append(item(f"loss-step:{name}", state=state, evidence=seen.looked,
                        catalog_id=next((f["catalog_id"] for f in seen.found if f["catalog_id"]),
                                        None),
                        step=name, loss_kind=kind, status=status, findings=seen.found,
                        observations=seen.observed))
    return out


def build(resolved, run_date: str, today: str, *, since: str | None = None) -> dict:
    contract = resolved.contract
    now = date.fromisoformat(today)
    start = date.fromisoformat(since) if since else None
    compared = sources(contract, run_date, now, start)
    lost = families(contract, run_date, start)
    ends = [date.fromisoformat(s["data_date"]) for s in compared if s.get("data_date")]
    end = max(ends, default=None)
    first = (start or end or now) - timedelta(days=56)
    events, gaps = timeline(contract, run_date, first, now)
    drops = []
    for source in compared:
        for metric, by in source.get("metrics", {}).items():
            swing = by.get("weekly_swing")
            for length, entry in by.items():
                if length == "weekly_swing" or (entry.get("relative_change") or 0) >= 0:
                    continue
                move = entry["relative_change"]
                drops.append(item(
                    f"drop:{source['source']}:{metric}:{length}d", state=ESTIMATED,
                    evidence=entry["evidence"], source=source["source"], metric=metric,
                    days=int(length), relative_change=move, weekly_swing=swing,
                    beyond_swing=None if swing is None or length != "7" else abs(move) > swing))
    read = any(s["state"] != NOT_READ for s in compared)
    return result("loss", run_date, state=ESTIMATED if read else NOT_READ,
                  reason=None if read else "no source has two readable windows",
                  since=since, excluded_days=sorted(excluded_map(contract)), drops=drops,
                  too_early=too_early(contract, run_date, now, end), sources=compared,
                  families=lost, steps=steps_check(contract, run_date, lost, compared),
                  timeline=events, gaps=gaps)
