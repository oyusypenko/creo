"""Equal windows over stored readings.

A day is covered by a reading only inside its stated window and up to its data
date. Excluded days are removed from both windows at the same offset, so both
sides lose the same number of days and stay aligned by weekday.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

from .. import runstore
from ..collectors import days, excluded_map, parse_day
from . import ESTIMATED, MEASURED, not_read, tidy
from .. import envelope

# Variants that hold another cut of the data and must never be summed with it.
SKIPPED_VARIANTS = ("hourly", "webMultimodal", "discover")
# Sources that return no row for a day or page without data.
OMITS_EMPTY_DAYS = ("search_ai_performance",)
# Two pre-aggregated page tables a console shows when it gives no daily rows per page.
PAIR_VARIANTS = ("last28", "prev28")
PAIR_LENGTH = 28


@dataclass
class Reading:
    run_date: str
    name: str
    capability: str
    env: dict
    start: date
    end: date

    @property
    def ref(self) -> str:
        return f"{self.run_date}/readings/{self.name}.json"

    @property
    def rows(self) -> list[dict]:
        return self.env.get("rows") or []

    @property
    def truncated(self) -> bool:
        return any(str(c).startswith("truncated") for c in self.env.get("caveats") or [])


@dataclass
class Pair:
    current: tuple[date, date]
    previous: tuple[date, date]
    current_days: list[date]
    previous_days: list[date]
    removed: list[str] = field(default_factory=list)  # excluded dates that caused removals

    def describe(self) -> dict:
        def span(window):
            return {"from": window[0].isoformat(), "to": window[1].isoformat()}
        length = (self.current[1] - self.current[0]).days + 1
        return {"current": span(self.current), "previous": span(self.previous),
                "length": length, "days_used_per_side": len(self.current_days),
                "excluded_days": self.removed}


def run_dates(contract, upto: str) -> list[str]:
    """Run folders dated on or before ``upto``, newest first."""
    base = runstore.runs_dir(contract)
    found = []
    for path in base.iterdir() if base.is_dir() else []:
        try:
            if path.is_dir() and runstore.check_date(path.name) <= upto:
                found.append(path.name)
        except runstore.RunStoreError:
            continue
    return sorted(found, reverse=True)


def load(contract, capability: str, upto: str) -> list[Reading]:
    """Usable readings of a capability from every run up to ``upto``, newest first."""
    out = []
    for run_date in run_dates(contract, upto):
        for name, env in runstore.list_readings(contract, run_date).items():
            base, _, variant = name.partition(".")
            if base != capability or variant in SKIPPED_VARIANTS or env.get("status") == "unavailable":
                continue
            span = env.get("window") or {}
            start, end = parse_day(span.get("from")), parse_day(span.get("to"))
            through = parse_day(env.get("data_through"))
            if not start or not end:
                continue
            end = min(end, through) if through else end
            if end >= start:
                out.append(Reading(run_date, name, capability, env, start, end))
    return out


def data_date(readings: list[Reading]) -> date | None:
    return max((r.end for r in readings), default=None)


def span(end: date, length: int) -> tuple[date, date]:
    return end - timedelta(days=length - 1), end


def pair(contract, end: date, length: int) -> Pair:
    """The ``length`` days ending at ``end`` against the ``length`` days before."""
    current, previous = span(end, length), span(end - timedelta(days=length), length)
    excluded = excluded_map(contract)
    now, before = days(*current), days(*previous)
    drop = {i for i in range(length)
            if now[i].isoformat() in excluded or before[i].isoformat() in excluded}
    removed = sorted(d.isoformat() for d in now + before if d.isoformat() in excluded)
    return Pair(current, previous, [d for i, d in enumerate(now) if i not in drop],
                [d for i, d in enumerate(before) if i not in drop], removed)


def cover(readings: list[Reading], wanted: list[date], usable) -> dict[date, Reading] | None:
    """For each wanted day the newest reading that covers it; None when one day has none."""
    chosen: dict[date, Reading] = {}
    candidates = [r for r in readings if usable(r)]
    for day in wanted:
        found = next((r for r in candidates if r.start <= day <= r.end), None)
        if found is None:
            return None
        chosen[day] = found
    return chosen


def tile(readings: list[Reading], start: date, end: date, usable) -> list[Reading] | None:
    """Non-overlapping whole readings that together cover exactly start..end."""
    by_start: dict[date, list[Reading]] = {}
    for reading in readings:
        stated_end = parse_day((reading.env.get("window") or {}).get("to"))
        if usable(reading) and reading.end == stated_end and start <= reading.start <= reading.end <= end:
            by_start.setdefault(reading.start, []).append(reading)
    failed: set[date] = set()

    def walk(day: date) -> list[Reading] | None:
        if day > end:
            return []
        if day in failed:
            return None
        for reading in by_start.get(day, []):
            rest = walk(reading.end + timedelta(days=1))
            if rest is not None:
                return [reading, *rest]
        failed.add(day)
        return None

    return walk(start)


def _number(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def daily_sum(readings: list[Reading], wanted: list[date], metric: str,
              removed: int = 0) -> tuple[dict, list[str]]:
    """Sum of the daily series over ``wanted``; (value record, readings used)."""
    chosen = cover(readings, wanted, lambda r: any(x.get("breakdown") == "date" for x in r.rows))
    if chosen is None or not wanted:
        return not_read("the stored daily series does not cover the whole window"), []
    total, used = 0, []
    series: dict[str, dict[str, dict]] = {}
    for day, reading in chosen.items():
        rows = series.setdefault(reading.ref, {r.get("date"): r for r in reading.rows
                                               if r.get("breakdown") == "date"})
        row = rows.get(day.isoformat())
        if row is None and reading.capability in OMITS_EMPTY_DAYS:
            value = 0
        else:
            value = _number((row or {}).get(metric))
        if value is None:
            return not_read(f"no {metric} value for {day.isoformat()}"), []
        total += value
        if reading.ref not in used:
            used.append(reading.ref)
    if removed:
        return envelope.value(tidy(total), ESTIMATED,
                              reason=f"{removed} day(s) removed for excluded days"), used
    return envelope.value(tidy(total)), used


@dataclass
class PageWindow:
    """Per-page sums of one window. ``values`` is None when the window was not read."""

    values: dict[str, dict] | None
    start: date | None = None
    end: date | None = None
    reason: str | None = None
    truncated: bool = False
    removed: int = 0
    evidence: list[str] = field(default_factory=list)

    def get(self, page: str, metric: str) -> dict:
        """The value record of one page; absent from a complete list means none."""
        if self.values is None:
            return not_read(self.reason)
        row = self.values.get(page)
        if row is None:
            if self.truncated:
                return not_read("the page list is truncated; an absent page may have data")
            value = 0
        else:
            value = row.get(metric)
        if value is None:
            return not_read(f"no {metric} value in the reading")
        if self.removed:
            return envelope.value(value, ESTIMATED,
                                  reason=f"{self.removed} day(s) removed for excluded days")
        return envelope.value(value, MEASURED)

    def window(self) -> dict | None:
        return {"from": self.start.isoformat(), "to": self.end.isoformat()} if self.start else None


def _page_rows(reading: Reading) -> list[dict]:
    return [r for r in reading.rows if r.get("breakdown") == "page" and r.get("page")]


def _dated(reading: Reading) -> bool:
    """Page rows carry dates, or an API read that returned no page at all."""
    rows = _page_rows(reading)
    if rows:
        return all(r.get("date") for r in rows)
    return reading.env.get("access") == "api"


def _undated(reading: Reading) -> bool:
    rows = _page_rows(reading)
    return bool(rows) and not any(r.get("date") for r in rows)


def _add(totals: dict, row: dict, metrics: tuple[str, ...]) -> None:
    entry = totals.setdefault(row["page"], {m: 0 for m in metrics} | {"_pos": 0.0, "_weight": 0})
    for metric in metrics:
        value = _number(row.get(metric))
        entry[metric] = None if value is None or entry[metric] is None else entry[metric] + value
    position, weight = _number(row.get("position")), _number(row.get("impressions"))
    if position is not None and weight:
        entry["_pos"] += position * weight
        entry["_weight"] += weight


def _finish(totals: dict, metrics) -> dict:
    out = {}
    for page, entry in totals.items():
        out[page] = {m: None if entry[m] is None else tidy(entry[m]) for m in metrics}
        out[page]["position"] = (round(entry["_pos"] / entry["_weight"], 4)
                                 if entry["_weight"] else None)
    return out


def pages(readings: list[Reading], wanted: list[date], window: tuple[date, date],
          metrics: tuple[str, ...], removed: int = 0) -> PageWindow:
    """Page sums for a window, from dated page rows or from whole-window page lists."""
    start, end = window
    totals: dict = {}
    chosen = cover(readings, wanted, _dated) if wanted else None
    if chosen is not None:
        used = {r.ref: r for r in chosen.values()}
        wanted_days = {(r.ref, d.isoformat()) for d, r in chosen.items()}
        for reading in used.values():
            for row in _page_rows(reading):
                if (reading.ref, row["date"]) in wanted_days:
                    _add(totals, row, metrics)
    else:
        whole = len(wanted) == (end - start).days + 1
        tiles = tile(readings, start, end, _undated) if whole else None
        if tiles is None:
            reason = ("excluded days cannot be removed from a page list without dates" if not whole
                      else "the stored page rows do not cover the whole window")
            return PageWindow(None, start, end, reason)
        used = {r.ref: r for r in tiles}
        for reading in tiles:
            for row in _page_rows(reading):
                _add(totals, row, metrics)
    return PageWindow(_finish(totals, metrics), start, end,
                      truncated=any(r.truncated for r in used.values()), removed=removed,
                      evidence=sorted(used))


def _saved(contract, readings: list[Reading], metrics: tuple[str, ...]
           ) -> tuple[Pair, PageWindow, PageWindow] | None:
    """The comparison of the ``last28`` and ``prev28`` readings; None when neither is stored.

    Both must be page tables of 28 whole days, and adjacent. A side that cannot
    be used has ``values`` None and the reason.
    """
    found: dict[str, Reading] = {}
    for reading in readings:  # newest run first
        variant = reading.name.partition(".")[2]
        if variant in PAIR_VARIANTS:
            found.setdefault(variant, reading)
    if not found:
        return None
    excluded = excluded_map(contract)
    sides, problems = {}, []
    for variant in PAIR_VARIANTS:
        reading = found.get(variant)
        if reading is None:
            problems.append(f"the {variant} reading is missing")
            continue
        stated_end = parse_day((reading.env.get("window") or {}).get("to"))
        length = (stated_end - reading.start).days + 1
        if length != PAIR_LENGTH:
            problems.append(f"the {variant} reading covers {length} days, not {PAIR_LENGTH}")
        elif reading.end != stated_end:
            problems.append(f"the data of the {variant} reading ends before its range does")
        elif not _undated(reading):
            problems.append(f"the {variant} reading has no page table")
        elif any(d.isoformat() in excluded for d in days(reading.start, reading.end)):
            problems.append(f"the {variant} range holds excluded days, which a page table "
                            "without dates cannot leave out")
        else:
            totals: dict = {}
            for row in _page_rows(reading):
                _add(totals, row, metrics)
            sides[variant] = PageWindow(_finish(totals, metrics), reading.start, reading.end,
                                        truncated=reading.truncated, evidence=[reading.ref])
    if len(sides) == 2 and sides["prev28"].end + timedelta(days=1) != sides["last28"].start:
        problems.append("the prev28 and last28 ranges are not adjacent")
    reason = "; ".join(problems) or None
    current = sides.get("last28") or PageWindow(None, reason=reason)
    previous = sides["prev28"] if not problems else PageWindow(None, reason=reason)
    end = current.end or found[next(iter(found))].end
    now_span = (current.start, current.end) if current.start else span(end, PAIR_LENGTH)
    then_span = (previous.start, previous.end) if previous.start else \
        span(now_span[0] - timedelta(days=1), PAIR_LENGTH)
    pairing = Pair(now_span, then_span, days(*now_span), days(*then_span))
    return pairing, current, previous


def page_pair(contract, readings: list[Reading], metrics: tuple[str, ...],
              length: int = PAIR_LENGTH) -> tuple[Pair, PageWindow, PageWindow]:
    """Page sums of the ``length`` days ending at the data date and of those before.

    Dated page rows come first. When they do not give both sides of a 28-day
    comparison, the saved ``last28`` and ``prev28`` tables are compared.
    """
    pairing = pair(contract, data_date(readings), length)
    removed = length - len(pairing.current_days)
    now = pages(readings, pairing.current_days, pairing.current, metrics, removed)
    before = pages(readings, pairing.previous_days, pairing.previous, metrics, removed)
    if length != PAIR_LENGTH or (now.values is not None and before.values is not None):
        return pairing, now, before
    saved = _saved(contract, readings, metrics)
    if saved is None:
        return pairing, now, before
    if saved[2].values is not None or now.values is None:
        return saved
    return pairing, now, PageWindow(None, before.start, before.end, saved[2].reason)


def latest_pages(readings: list[Reading], metrics: tuple[str, ...]) -> PageWindow:
    """The newest page list with its own stated window, whatever its length."""
    for reading in readings:
        if _undated(reading):
            totals: dict = {}
            for row in _page_rows(reading):
                _add(totals, row, metrics)
            return PageWindow(_finish(totals, metrics), reading.start, reading.end,
                              truncated=reading.truncated, evidence=[reading.ref])
    return PageWindow(None, reason="no stored reading holds a page list with a stated window")


def outcome_rows(readings: list[Reading], start: date, end: date
                 ) -> tuple[list[dict] | None, list[str]]:
    """Rows of the outcomes readings that tile the window exactly."""
    tiles = tile(readings, start, end, lambda r: bool(r.rows))
    if tiles is None:
        return None, []
    return [row for r in tiles for row in r.rows], [r.ref for r in tiles]


def cells(rows: list[dict], column: str) -> dict:
    """Sum one outcomes column over the rows; suppressed and null are never zero."""
    if not rows:
        return not_read("no row")
    values = [r.get(column) for r in rows]
    if "suppressed" in values:
        return not_read("suppressed cell(s)")
    if any(_number(v) is None for v in values):
        return not_read(f"missing {column} value(s)")
    return envelope.value(sum(values))


def panel_document(contract, name: str, upto: str) -> tuple[dict | None, str | None]:
    """The newest stored ``panel/<name>.json`` and its reference."""
    for run_date in run_dates(contract, upto):
        found = runstore.load_json(contract, run_date, f"panel/{name}.json")
        if isinstance(found, dict):
            return found, f"{run_date}/panel/{name}.json"
    return None, None


def landing(contract, upto: str) -> tuple[list[dict] | None, dict | None, str | None]:
    """(rows, window, reference) of a stored landing report (document or envelope)."""
    document, ref = panel_document(contract, "landing", upto)
    if document is None or document.get("status") == "unavailable":
        return None, None, None
    columns = document.get("columns")
    rows = [dict(zip(columns, r)) if isinstance(r, list) else r
            for r in document.get("rows") or []] if columns else document.get("rows") or []
    span_ = document.get("window") or document.get("query") or {}
    win = {"from": span_.get("from"), "to": span_.get("to")}
    return [r for r in rows if isinstance(r, dict) and r.get("path")], win, ref
