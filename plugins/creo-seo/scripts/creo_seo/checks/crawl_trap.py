"""Crawl traps from sitemap URLs and a bounded crawl (catalog IDX-07).

The counts below are engine heuristics that select URL groups for a person to
read. They are not limits published by any search engine.
"""

from __future__ import annotations

import re
from urllib.parse import parse_qsl, urlsplit

from . import Context, check, finding

MANY_QUERIES = 20  # distinct query strings of one path
MANY_PAGES = 30  # distinct page numbers or dates of one series
FAR_PAGE = 1000
FACET_NAMES = 3  # parameters combined in one URL
FACET_SETS = 4  # distinct combinations on one path

SESSION = frozenset("sid sessionid session_id session phpsessid jsessionid aspsessionid "
                    "sessid cfid cftoken".split())
PAGE_NAMES = frozenset(("page", "p", "offset", "start", "pg"))
DATE_NAMES = frozenset(("date", "month", "year", "day", "week"))
_PAGE_PATH = re.compile(r"^(.*?/page)/(\d+)/?$")
_DATE_PATH = re.compile(r"^(.*?)/((?:19|20)\d\d)/(\d{1,2})(?:/(\d{1,2}))?/?$")
_AGENTS = ("Googlebot", "Bingbot")


def analyse(urls: list[str], today_year: int) -> list[tuple[str, str, int, str]]:
    """(kind, message, number of URLs, sample URL) for every suspicious group."""
    queries: dict[str, set[str]] = {}
    names: dict[str, set[frozenset[str]]] = {}
    series: dict[tuple[str, str], set[str]] = {}
    samples: dict = {}
    sessions: list[str] = []
    for url in dict.fromkeys(urls):
        parts = urlsplit(url)
        pairs = parse_qsl(parts.query, keep_blank_values=True)
        keys = frozenset(k.lower() for k, _ in pairs)
        base = f"{parts.netloc}{parts.path}"
        if keys & SESSION or ";jsessionid=" in parts.path.lower():
            sessions.append(url)
        if parts.query:
            queries.setdefault(base, set()).add(parts.query)
            names.setdefault(base, set()).add(keys)
            samples.setdefault(base, url)
        for key, value in pairs:
            if key.lower() in PAGE_NAMES | DATE_NAMES:
                kind = "pagination" if key.lower() in PAGE_NAMES else "calendar"
                series.setdefault((kind, f"{base}?{key}"), set()).add(value)
                samples.setdefault(f"{base}?{key}", url)
        for kind, pattern in (("pagination", _PAGE_PATH), ("calendar", _DATE_PATH)):
            found = pattern.match(parts.path)
            if found:
                label = f"{parts.netloc}{found[1]}/"
                series.setdefault((kind, label), set()).add("/".join(v for v in found.groups()[1:] if v))
                samples.setdefault(label, url)
    out = []
    if sessions:
        out.append(("session", "URLs carry a session identifier", len(sessions), sessions[0]))
    for base, found in queries.items():
        combined = [s for s in names[base] if len(s) >= FACET_NAMES]
        if combined and len(names[base]) >= FACET_SETS:
            out.append(("facets", f"{base}: filter parameters combine ({len(names[base])} "
                        "combinations)", len(found), samples[base]))
        elif len(found) >= MANY_QUERIES:
            out.append(("parameters", f"{base}: {len(found)} distinct query strings", len(found),
                        samples[base]))
    for (kind, label), values in series.items():
        numbers = [int(v) for v in values if v.isdigit()]
        years = [int(v[:4]) for v in values if re.match(r"(19|20)\d\d", v)]
        endless = (len(values) >= MANY_PAGES
                   or kind == "pagination" and numbers and max(numbers) >= FAR_PAGE
                   or kind == "calendar" and years and max(years) > today_year + 2)
        if endless:
            out.append((kind, f"{label}: {kind} with {len(values)} values and no visible end",
                        len(values), samples[label]))
    return out


@check("crawl_trap", "IDX-07")
def crawl_traps(context: Context) -> list[dict]:
    listed = [e.loc for e in context.sitemaps.urls if context.view.is_site(e.loc)]
    result = context.crawl()
    linked = [t for targets in result.links.values() for t in targets]
    urls = [*listed, *result.pages, *linked]
    _, rules, _ = context.robots(context.hosts()[0])
    out = []
    for kind, message, count, sample in analyse(urls, context.today.year):
        parts = urlsplit(sample)
        path = parts.path + (f"?{parts.query}" if parts.query else "")
        blocked = rules is not None and not any(rules.is_allowed(a, path) for a in _AGENTS)
        level = "fail" if kind == "session" else "warn"
        if blocked and context.contract.stage != "prelaunch":
            level, message = "info", f"{message}; robots.txt closes it to search crawlers"
        out.append(finding("crawl_trap", level, message, url=sample, catalog="IDX-07",
                           family=context.family_of(sample), state="sampled", n=count))
    if result.truncated:
        out.append(finding("crawl_trap", "info", f"the crawl stopped at a cap after "
                           f"{len(result.pages)} pages; other groups may exist",
                           url=context.view.public_origin, state="sampled", n=len(result.pages)))
    return out
