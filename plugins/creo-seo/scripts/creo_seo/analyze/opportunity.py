"""Converting pages with little AI exposure, and the opportunity ranking.

The ranking is the plan's rubric, from the site's own numbers only:

    monthly opportunity = impressions
                          x (median CTR at the target position - current CTR)
                          x rate to the primary step
                          x rate from that step to a paying customer
                          x customer value
    priority            = opportunity x confidence x ICP fit / effort in days

When the run holds ``lists/query-map.json`` (``research query-map``), it adds
what the page readings lack: a page's position, and the median CTR at a target
position when fewer pages than needed rank there (from query and page rows).

No external click curve is used. A number the readings do not hold is either
given by the caller or the item is listed as "cannot rank: <number>".
"""

from __future__ import annotations

import statistics
from datetime import timedelta
from urllib.parse import urldefrag

from .. import live, market, runstore, market_uses
from . import (ESTIMATED, NOT_READ, UNAVAILABLE, declared, estimated, family_id, item, known,
               path_of, result, tidy, windows)
from .exposure import Columns

SEARCH_METRICS = ("impressions", "clicks")
LENGTH = 28
RATE_LENGTHS = (90, 28)       # the plan attributes value over 90 to 180 days
MIN_PAGES_FOR_MEDIAN = 3      # fewer pages at a position give no median
RATE_CHANNELS = ("organic_search", "ai_assistant")
PAYING_STEP = "paid"
CONVERTING_NOTE = ("inferred candidates: low exposure can mean nobody asks an assistant about "
                   "the topic; a candidate enters the queue only after the prompt panel or the "
                   "loss check shows a cause")


# -- converting pages --------------------------------------------------------

def _limits(resolved, citations: float, referrals: float) -> dict:
    return {"google_ai": ("impressions", resolved.effective["alarms"]["ai_zero_click_min_impressions"]),
            "bing_ai": ("citations", citations), "assistant_referrals": ("sessions", referrals)}


def _little(values: dict, limits: dict) -> tuple[bool | None, list[str]]:
    """(little in every column that exists, columns that were not read).

    Google AI counts as little below the zero-click threshold; citations and
    referrals at or below their limit. None when nothing can be decided.
    """
    unread, seen = [], False
    for name, (metric, limit) in limits.items():
        record = values[name][metric]
        if record["state"] == UNAVAILABLE:
            continue
        if record["value"] is None:
            unread.append(name)
            continue
        seen = True
        if record["value"] > limit or (name == "google_ai" and record["value"] >= limit):
            return False, unread
    return (True if seen and not unread else None), unread


def converting_pages(resolved, run_date: str, *, little_citations: float = 0,
                     little_referrals: float = 0) -> dict:
    contract = resolved.contract
    columns = Columns(contract, run_date)
    limits = _limits(resolved, little_citations, little_referrals)
    base = {"columns": columns.describe(), "candidates": [], "undetermined": [],
            "label": CONVERTING_NOTE,
            "little_means": {"google_ai_impressions_below": limits["google_ai"][1],
                             "bing_ai_citations_at_most": little_citations,
                             "assistant_sessions_at_most": little_referrals}}
    outcomes = columns.assistant
    if not declared(contract, "outcomes") or not outcomes.primary:
        return result("converting-pages", run_date, state=UNAVAILABLE,
                      reason="needs the outcomes capability and a funnel with a primary step", **base)
    if not columns.any_source():
        return result("converting-pages", run_date, state=UNAVAILABLE,
                      reason="needs at least one AI exposure source", **base)
    if outcomes.rows is None:
        return result("converting-pages", run_date, state=NOT_READ, reason=outcomes.reason, **base)

    subjects = [(f.id, f.id, None, outcomes.conversions(f.id), columns.family(f.id))
                for f in contract.families]
    for path in sorted({r["path"] for r in outcomes.landing or []}):
        url = contract.url.rstrip("/") + path
        url = next((u for u in (columns.google.pages.values or {}) if path_of(u) == path), url)
        subjects.append((path, family_id(contract, url), path,
                         windows.cells(outcomes.page_rows(path), outcomes.primary),
                         columns.page(url)))
    evidence = columns.evidence() + ([outcomes.landing_ref] if outcomes.landing_ref else [])
    candidates, undetermined = [], []
    for key, family, path, conversions, values in subjects:
        ident = f"converting-page:{path}" if path else f"converting-family:{key}"
        entry = item(ident, state=ESTIMATED, evidence=evidence, family=family, page=path,
                     conversions=conversions, **values)
        if known(conversions) is None:
            undetermined.append({**entry, "state": NOT_READ,
                                 "why": f"conversions: {conversions.get('reason')}"})
            continue
        if conversions["value"] <= 0:
            continue
        little, unread = _little(values, limits)
        if little:
            candidates.append({**entry, "inferred": True})
        elif little is None:
            undetermined.append({**entry, "state": NOT_READ,
                                 "why": "exposure not read: " + ", ".join(unread or ["all columns"])})
    candidates.sort(key=lambda e: (-e["conversions"]["value"], e["id"]))
    return result("converting-pages", run_date, state=ESTIMATED,
                  **{**base, "candidates": candidates, "undetermined": undetermined},
                  page_level="from panel/landing.json" if outcomes.landing is not None else
                  "no landing report stored: families only")


# -- opportunity --------------------------------------------------------------

class Medians:
    """The site's own median CTR by rounded position, split by AI exposure."""

    def __init__(self, pages: windows.PageWindow, ai: windows.PageWindow, queries=None):
        self.buckets = self._bucket((pages.values or {}).items(), ai)
        self.queries = self._bucket(((r["page"], r) for rows in (queries or {}).values()
                                     for r in rows), ai)

    @staticmethod
    def _bucket(rows, ai: windows.PageWindow) -> dict[tuple, list[float]]:
        buckets: dict[tuple, list[float]] = {}
        for url, row in rows:
            if not row.get("impressions") or row.get("position") is None or row.get("clicks") is None:
                continue
            position = round(row["position"])
            ctr = row["clicks"] / row["impressions"]
            exposed = exposure_of(ai, url)
            buckets.setdefault((position, None), []).append(ctr)
            if exposed is not None:
                buckets.setdefault((position, exposed), []).append(ctr)
        return buckets

    def get(self, position: int, exposed: bool | None) -> tuple[float | None, dict]:
        keys = [(position, exposed)] if exposed is not None else []
        for buckets, unit in ((self.buckets, "pages"), (self.queries, "query_rows")):
            for key in [*keys, (position, None)]:
                values = buckets.get(key, [])
                if len(values) >= MIN_PAGES_FOR_MEDIAN:
                    split = "all pages" if key[1] is None else \
                        "AI exposed" if key[1] else "not AI exposed"
                    about = {"position": position, unit: len(values), "split": split}
                    if unit == "query_rows":
                        about["source"] = "query and page rows of lists/query-map.json"
                    return statistics.median(values), about
        return None, {"position": position, "pages": len(self.buckets.get((position, None), []))}


def query_rows(contract, run_date: str) -> dict[str, list[dict]]:
    """Query rows of this run's query map by canonical page; empty without one."""
    document = runstore.load_json(contract, run_date, "lists/query-map.json") or {}
    out: dict[str, list[dict]] = {}
    for row in document.get("rows") or []:
        if row.get("page"):
            out.setdefault(live.canonical_form(urldefrag(row["page"])[0]), []).append(row)
    return out


def _position(rows: list[dict]) -> float | None:
    """Impression-weighted position of a page over its queries."""
    placed = [r for r in rows if r.get("position") is not None and r.get("impressions")]
    weight = sum(r["impressions"] for r in placed)
    return round(sum(r["position"] * r["impressions"] for r in placed) / weight, 2) \
        if weight else None


def _queries(rows: list[dict]) -> list[dict]:
    """The five most shown queries of a page, each with its position and CTR."""
    return [{"query": r["query"], "position": r.get("position"), "impressions": r["impressions"],
             "ctr": None if r.get("clicks") is None or not r["impressions"]
             else round(r["clicks"] / r["impressions"], 6)}
            for r in sorted(rows, key=lambda r: -r["impressions"])[:5]]


def exposure_of(ai: windows.PageWindow, url: str) -> bool | None:
    """Did the page have AI impressions; None when that cannot be told."""
    if ai.values is None:
        return None
    record = ai.get(url, "impressions")
    return None if record["value"] is None else record["value"] > 0


class Rates:
    """Conversion rates from landing page, then family, then the whole site."""

    def __init__(self, contract, run_date: str, minimum: int):
        self.minimum = minimum
        self.rows, self.window, self.evidence = None, None, []
        readings = windows.load(contract, "outcomes", run_date) \
            if declared(contract, "outcomes") else []
        end = windows.data_date(readings)
        for length in RATE_LENGTHS if end else ():
            start = end - timedelta(days=length - 1)
            rows, used = windows.outcome_rows(readings, start, end)
            if rows is not None:
                self.rows, self.evidence = rows, used
                self.window = {"from": start.isoformat(), "to": end.isoformat(), "days": length}
                break
        self.landing, self.landing_window, self.landing_ref = windows.landing(contract, run_date)

    def _levels(self, path: str, family: str | None):
        landing = [r for r in self.landing or [] if r.get("path") == path]
        yield "page", landing
        if family:
            yield "family", [r for r in self.rows or [] if r.get("family") == family]
        yield "site average", self.rows or []

    def rate(self, path: str, family: str | None, step: str, base: str) -> dict | None:
        """step/base at the first level with enough conversions; organic plus AI."""
        for level, rows in self._levels(path, family):
            chosen = [r for r in rows if r.get("channel") in RATE_CHANNELS]
            top, bottom = windows.cells(chosen, step), windows.cells(chosen, base)
            if known(top) is None or not known(bottom) or known(bottom) < self.minimum:
                continue
            if base == "sessions" and top["value"] < self.minimum:
                continue
            return {"value": round(top["value"] / bottom["value"], 6), "state": ESTIMATED,
                    "level": level, "numerator": top["value"], "denominator": bottom["value"]}
        return None


def _override(inputs: dict, key: str, family: str | None, page: str):
    """A caller's number: per page, then per family, then for all items."""
    for scope in ((inputs.get("pages") or {}).get(page),
                  (inputs.get("families") or {}).get(family), inputs):
        if isinstance(scope, dict) and isinstance(scope.get(key), (int, float)):
            return scope[key]
    return None


def _score(page: str, row: dict, contract, inputs: dict, medians: Medians, rates: Rates,
           ai: windows.PageWindow, paying: str | None, queries: list[dict]) -> dict:
    family = family_id(contract, page)
    missing, notes, used = [], [], {}
    impressions, clicks = row.get("impressions"), row.get("clicks")
    if not impressions:
        missing.append("impressions")
    if clicks is None:
        missing.append("clicks")
    used["impressions"] = {"value": impressions, "source": "search_performance, 28 days as a month"}
    current = clicks / impressions if impressions and clicks is not None else None
    used["current_ctr"] = {"value": current if current is None else round(current, 6),
                           "source": "search_performance"}

    position, source = row.get("position"), "search_performance"
    if position is None and queries:
        position, source = _position(queries), "lists/query-map.json"
    if position is not None:
        used["current_position"] = {"value": position, "source": source}
    if queries:
        used["queries"] = _queries(queries)

    target = _override(inputs, "target_position", family, page)
    gap = None
    if target is None:
        missing.append("target position")
    else:
        median, about = medians.get(round(target), exposure_of(ai, page))
        used["target_position"] = {"value": target, "source": "caller"}
        used["median_ctr"] = {"value": None if median is None else round(median, 6),
                              "source": "the site's own pages", **about}
        if median is None:
            missing.append(f"median CTR at position {round(target)} from the site's own pages")
        elif current is not None:
            gap = max(median - current, 0)

    path = path_of(page)
    primary = (contract.funnel or {}).get("primary")
    to_primary = rates.rate(path, family, primary, "sessions") if primary else None
    if to_primary is None:
        missing.append("conversion rate to the primary step")
    used["rate_to_primary"] = to_primary
    to_paying = None
    if paying is None:
        missing.append("the paying-customer funnel step")
    elif paying == primary:
        to_paying = {"value": 1, "state": ESTIMATED, "level": "the primary step is the paying step"}
    else:
        to_paying = rates.rate(path, family, paying, primary) if primary else None
        if to_paying is None:
            missing.append(f"conversion rate from {primary} to {paying}")
    used["rate_to_paying"] = to_paying

    value = _override(inputs, "customer_value", family, page)
    if value is None:
        missing.append("customer value")
    used["customer_value"] = {"value": value, "source": "caller"}

    opportunity = None
    if not missing:
        opportunity = tidy(impressions * gap * to_primary["value"] * to_paying["value"] * value)
    factors = {}
    for key, label in (("confidence", "confidence"), ("icp_fit", "ICP fit")):
        given = _override(inputs, key, family, page)
        factors[key] = 1 if given is None else given
        used[key] = {"value": factors[key], "source": "caller" if given is not None else "default 1"}
        if given is None:
            notes.append(f"{label} not supplied: 1 used")
    effort = _override(inputs, "effort_days", family, page)
    used["effort_days"] = {"value": effort, "source": "caller"}
    priority = None
    if opportunity is not None and effort and effort > 0:
        priority = tidy(opportunity * factors["confidence"] * factors["icp_fit"] / effort)
    cannot = list(missing) + ([] if effort and effort > 0 else ["effort in days"])
    return item(
        f"opportunity:{page}", state=ESTIMATED if opportunity is not None else NOT_READ,
        evidence=None, family=family, page=page,
        opportunity=estimated(opportunity, "the plan's rubric, to calibrate on this site")
        if opportunity is not None else {"value": None, "state": NOT_READ,
                                         "reason": "cannot rank: " + ", ".join(missing)},
        priority=estimated(priority, "opportunity x confidence x ICP fit / effort days")
        if priority is not None else {"value": None, "state": NOT_READ,
                                      "reason": "cannot rank: " + ", ".join(cannot)},
        cannot_rank=cannot, inputs=used, notes=notes)


def _market_columns(entry: dict, support: dict) -> None:
    """Estimates of the market data service as extra columns; only when there are readings."""
    volume = support["gap_volume"].get(entry["family"])
    if volume is not None:
        entry["gap_volume"] = estimated(volume, "keyword gap of the family, market data estimate")
    links = support["linking_domains"].get(live.canonical_form(entry["page"]))
    if links is not None:
        entry["linking_domains"] = estimated(links, "market data estimate")


def _rank_key(entry: dict) -> tuple:
    priority, opportunity = known(entry["priority"]), known(entry["opportunity"])
    return (priority is None, -(priority or 0), opportunity is None, -(opportunity or 0),
            -((entry.get("gap_volume") or {}).get("value") or 0),
            -((entry.get("linking_domains") or {}).get("value") or 0),
            -(entry["inputs"]["impressions"]["value"] or 0), entry["page"])


def opportunity(resolved, run_date: str, *, inputs: dict | None = None,
                min_conversions: int = 1) -> dict:
    """Rank pages by the plan's rubric; ``inputs`` holds the caller's numbers."""
    found = _ranked(resolved, run_date, inputs, min_conversions)
    near = market_uses.near_first_page(resolved.contract, run_date)
    if near:  # a separate list of estimates; it takes no part in the ranking
        found["near_first_page"] = near
    return found


def _ranked(resolved, run_date: str, inputs: dict | None, min_conversions: int) -> dict:
    contract = resolved.contract
    inputs = inputs or {}
    if not declared(contract, "search_performance"):
        return result("opportunity", run_date, state=UNAVAILABLE,
                      reason="sources.search_performance is not declared", items=[])
    readings = windows.load(contract, "search_performance", run_date)
    end = windows.data_date(readings)
    if end is None:
        return result("opportunity", run_date, state=NOT_READ,
                      reason="no stored search_performance reading", items=[])
    pages = windows.page_pair(contract, readings, SEARCH_METRICS, LENGTH)[1]
    removed = pages.removed
    if pages.values is None:
        return result("opportunity", run_date, state=NOT_READ, reason=pages.reason, items=[],
                      window=pages.window())
    ai = Columns(contract, run_date).google.pages
    mapped = query_rows(contract, run_date)
    medians = Medians(pages, ai, mapped)
    rates = Rates(contract, run_date, max(min_conversions, 1))
    steps = [s["id"] for s in (contract.funnel or {}).get("steps", [])]
    paying = inputs.get("paying_step") or (PAYING_STEP if PAYING_STEP in steps else None)
    if paying is not None and paying not in steps:
        paying = None
    evidence = pages.evidence + rates.evidence + (ai.evidence if ai.values is not None else []) \
        + ([rates.landing_ref] if rates.landing_ref else [])
    if mapped:
        evidence.append(f"{run_date}/lists/query-map.json")
    items = [_score(url, row, contract, inputs, medians, rates, ai, paying,
                    mapped.get(live.canonical_form(url), []))
             for url, row in pages.values.items()]
    support = market.support(contract, run_date)
    for entry in items:
        _market_columns(entry, support)
    items.sort(key=_rank_key)
    rank = 0
    for entry in items:
        entry["evidence"] = evidence
        entry["rank"] = None
        if known(entry["opportunity"]) is not None:
            rank += 1
            entry["rank"] = rank
    caveats = ["a working rubric to calibrate on this site's data, not a published standard"]
    if pages.truncated:
        caveats.append("the search page list is truncated: MSR-02")
    if removed:
        caveats.append(f"{removed} excluded day(s) removed from the 28-day window")
    return result("opportunity", run_date, state=ESTIMATED, items=items, window=pages.window(),
                  rate_window=rates.window, caveats=caveats)
