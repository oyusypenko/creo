"""The query map: which queries land on which pages and page families.

Rules enforced here:

* The raw input is kept as it arrived; the filtered map is a second document.
* One priority scheme (P0 to P3). No intent labels and no clusters by guess.
* "No clicks" is judged from page totals when they exist, because query rows
  leave out anonymized queries.
* A table of exactly 1,000 rows is truncated.
"""

from __future__ import annotations

import re
from datetime import date
from urllib.parse import urldefrag, urlsplit

from .. import envelope
from ..collectors import ROW_CAP, BadInput, gsc
from ..collectors import exports

# Engine heuristics for a 90-day window; no search engine publishes them.
P0_MIN_IMPRESSIONS = 50
P0_MAX_POSITION = 20.0
P1_MIN_IMPRESSIONS = 100
P1_POSITIONS = (4.0, 30.0)
P2_MIN_IMPRESSIONS = 30
DEFAULT_MIN_IMPRESSIONS = 10
DEFAULT_DAYS = 90

QUERY_WORDS = ("top queries", "query")
PAGE_WORDS = ("top pages", "landing page", "page", "url")
NO_BRAND = "brand split not available"


def from_api(service, site: str, start: date, end: date, search_type: str = "web") -> dict:
    """Two requests: query by page, and page totals."""
    base = {"startDate": start.isoformat(), "endDate": end.isoformat(), "type": search_type}

    def rows(names: tuple[str, ...]) -> list[dict]:
        found = gsc.query(service, site, {**base, "dimensions": list(names)})
        return [{**dict(zip(names, item.get("keys") or [])),
                 **{m: item.get(m) for m in ("clicks", "impressions", "position")}}
                for item in found]

    return {"query_page": rows(("query", "page")), "query": [], "page": rows(("page",)),
            "truncated": []}


def from_tables(tables: list[dict]) -> dict:
    """Owner's export tables, sorted by the columns they carry."""
    raw: dict = {"query_page": [], "query": [], "page": [], "truncated": []}
    for table in tables:
        header = table["header"]
        query = exports._column(header, *QUERY_WORDS)
        page = exports._column(header, *PAGE_WORDS)
        impressions = exports._column(header, "impressions")
        if not impressions or not (query or page):
            continue
        clicks = exports._column(header, "clicks")
        position = exports._column(header, "position")
        kind = "query_page" if query and page else "query" if query else "page"
        for line in table["rows"]:
            row = {"clicks": exports._num(line.get(clicks)) if clicks else None,
                   "impressions": exports._num(line.get(impressions)),
                   "position": exports._num(line.get(position)) if position else None}
            if query:
                row["query"] = line.get(query)
            if page:
                row["page"] = line.get(page)
            raw[kind].append(row)
        if len(table["rows"]) == ROW_CAP:
            raw["truncated"].append(table["name"])
    if not (raw["query_page"] or raw["query"] or raw["page"]):
        raise BadInput("the export has no table with query or page and impressions columns")
    return raw


def from_reading(env: dict) -> dict:
    """The query rows of a stored reading; its page rows when it has them."""
    def rows(name: str) -> list[dict]:
        return [{name: r[name], **{m: r.get(m) for m in ("clicks", "impressions", "position")}}
                for r in env.get("rows") or []
                if r.get("breakdown") == name and r.get(name) and not r.get("date")]

    cut = any(str(c).startswith("truncated") for c in env.get("caveats") or [])
    return {"query_page": [], "query": rows("query"), "page": rows("page"),
            "truncated": ["the stored reading"] if cut else []}


def _total(values: list) -> int | float | None:
    return None if any(v is None for v in values) else sum(values)


def aggregate(rows: list[dict], keys: tuple[str, ...]) -> list[dict]:
    """One row per key. A #fragment is the same page; position is weighted by impressions."""
    groups: dict[tuple, list[dict]] = {}
    for row in rows:
        clean = dict(row)
        if clean.get("page"):
            clean["page"] = urldefrag(clean["page"])[0]
        if all(clean.get(k) for k in keys):
            groups.setdefault(tuple(clean[k] for k in keys), []).append(clean)
    out = []
    for key, items in groups.items():
        impressions = _total([i.get("impressions") for i in items])
        positioned = [i for i in items if i.get("position") is not None and i.get("impressions")]
        weight = sum(i["impressions"] for i in positioned)
        position = (round(sum(i["position"] * i["impressions"] for i in positioned) / weight, 2)
                    if weight else None)
        out.append({**dict(zip(keys, key)), "impressions": impressions,
                    "clicks": _total([i.get("clicks") for i in items]), "position": position})
    return out


def priority(family, impressions: int, position: float | None) -> str:
    """P0: conversion page family, 50+ impressions or position 20 or better.
    P1: 100+ impressions at positions 4 to 30. P2: any other declared family
    with 30+ impressions. P3: the rest."""
    if family is not None and family.conversion_page and (
            impressions >= P0_MIN_IMPRESSIONS
            or (position is not None and position <= P0_MAX_POSITION)):
        return "P0"
    low, high = P1_POSITIONS
    if impressions >= P1_MIN_IMPRESSIONS and position is not None and low <= position <= high:
        return "P1"
    if family is not None and impressions >= P2_MIN_IMPRESSIONS:
        return "P2"
    return "P3"


def brand_terms(contract) -> list[str]:
    terms = (contract.source("search_performance") or {}).get("brand_terms") or []
    return [t.strip().lower() for t in terms if isinstance(t, str) and t.strip()]


def _brand_split(rows: list[dict], terms: list[str]) -> dict:
    """Branded means the query contains a brand term, ignoring case."""
    if not terms:
        return {"available": False, "reason": NO_BRAND}
    out: dict = {"available": True, "terms": len(terms)}
    for name, wanted in (("branded", True), ("non_branded", False)):
        part = [r for r in rows if r["branded"] is wanted]
        clicks = _total([r["clicks"] for r in part])
        out[name] = {"queries": len({r["query"] for r in part}),
                     "impressions": sum(r["impressions"] for r in part),
                     "clicks": clicks}
    return out


def _competing(rows: list[dict]) -> list[dict]:
    """A query with two or more landing pages that each pass the impression floor."""
    by_query: dict[str, list[dict]] = {}
    for row in rows:
        if row["page"]:
            by_query.setdefault(row["query"], []).append(row)
    out = [{"query": query, "impressions": sum(r["impressions"] for r in items),
            "pages": [{k: r[k] for k in ("page", "family", "impressions", "clicks", "position")}
                      for r in sorted(items, key=lambda r: -r["impressions"])]}
           for query, items in by_query.items() if len(items) > 1]
    return sorted(out, key=lambda item: -item["impressions"])


def _groups(rows: list[dict]) -> list[dict]:
    """Queries grouped by page family and landing page."""
    found: dict[tuple, list[dict]] = {}
    for row in rows:
        if row["page"]:
            found.setdefault((row["family"], row["page"]), []).append(row)
    out = [{"family": family, "page": page, "impressions": sum(r["impressions"] for r in items),
            "clicks": _total([r["clicks"] for r in items]),
            "queries": [r["query"] for r in sorted(items, key=lambda r: -r["impressions"])]}
           for (family, page), items in found.items()]
    return sorted(out, key=lambda g: (g["family"] or "~", -g["impressions"], g["page"]))


def build(contract, raw: dict, *, min_impressions: int = DEFAULT_MIN_IMPRESSIONS,
          exclude: list[str] | None = None, access: str, window: dict | None = None,
          caveats: list[str] | None = None) -> dict:
    """The filtered map as an envelope; ``raw`` is only read."""
    try:
        patterns = [re.compile(p, re.IGNORECASE) for p in exclude or []]
    except re.error as exc:
        raise BadInput(f"--exclude is not a regular expression: {exc}") from None
    notes = list(caveats or [])
    joined = bool(raw["query_page"])
    source_rows = (aggregate(raw["query_page"], ("query", "page")) if joined
                   else aggregate(raw["query"], ("query",)))
    terms = brand_terms(contract)
    rows, counts = [], {"input": len(source_rows), "below_minimum": 0, "excluded": 0,
                        "unreadable": 0}
    for item in source_rows:
        if item["impressions"] is None:
            counts["unreadable"] += 1
        elif item["impressions"] < min_impressions:
            counts["below_minimum"] += 1
        elif any(p.search(item["query"]) for p in patterns):
            counts["excluded"] += 1
        else:
            page = item.get("page")
            family = contract.family_for(urlsplit(page).path or "/") if page else None
            position = item["position"]
            rows.append({
                "query": item["query"], "page": page, "family": family.id if family else None,
                "branded": any(t in item["query"].lower() for t in terms) if terms else None,
                "impressions": item["impressions"], "clicks": item["clicks"], "position": position,
                "priority": priority(family, item["impressions"], position),
                "opportunity": (round(item["impressions"] / max(position, 1.0), 2)
                                if position is not None else None)})
    counts["kept"] = len(rows)
    rows.sort(key=lambda r: (r["priority"], -(r["opportunity"] or 0), r["query"]))

    pages = aggregate(raw["page"], ("page",))
    if not pages and joined:
        pages = aggregate(raw["query_page"], ("page",))
        notes.append("pages without clicks are judged from named queries only; anonymized "
                     "queries are not in the rows")
    no_clicks = []
    for item in pages:
        if item["clicks"] == 0 and (item["impressions"] or 0) >= min_impressions:
            family = contract.family_for(urlsplit(item["page"]).path or "/")
            no_clicks.append({**item, "family": family.id if family else None})
    no_clicks.sort(key=lambda p: (-p["impressions"], p["page"]))

    if not joined:
        notes.append("the input has no table with both query and page: grouping by landing page "
                     "and competing pages are not available")
    if not terms:
        notes.append(NO_BRAND + ": sources.search_performance.brand_terms is not set")
    if raw["truncated"]:
        notes.append(f"truncated: exactly {ROW_CAP} rows in {', '.join(raw['truncated'])}; "
                     "an absent query or page may have data")
    notes.append("priority thresholds were set for a 90-day window; positions are averages")
    empty = not (source_rows or pages)
    env = envelope.make(
        "query_map", rows, source="search performance", access=access, window=window,
        status="unavailable" if empty else "partial" if raw["truncated"] or not joined else "ok",
        reason="the source returned no query or page row" if empty else None, caveats=notes)
    env.update({"min_impressions": min_impressions, "counts": counts,
                "truncated": bool(raw["truncated"]),
                "brand_split": _brand_split(rows, terms),
                "groups": _groups(rows) if joined else None,
                "competing": _competing(rows) if joined else None,
                "no_click_pages": no_clicks if (raw["page"] or joined) else None})
    return env


def add_market(env: dict, gap: dict) -> str:
    """Put the data service's volume and difficulty beside the map; they rank nothing.

    Returns the line to print. Matching rows get ``*_estimate`` fields.
    """
    rows = gap.get("rows") or []
    by_query = {" ".join(r["keyword"].split()).casefold(): r for r in rows}
    for row in env["rows"]:
        found = by_query.get(" ".join(row["query"].split()).casefold())
        if found:
            row["volume_estimate"] = found.get("volume")
            row["difficulty_estimate"] = found.get("difficulty")
    env["market_gap"] = {"basis": "estimate", "data_date": gap.get("data_date"),
                         "partial": gap.get("partial"), "rows": rows}
    partial = ", partial" if gap.get("partial") else ""
    return (f"keyword gap of the data service: {len(rows)} searches with volume and difficulty "
            f"(estimate, data {gap.get('data_date')}{partial})")
