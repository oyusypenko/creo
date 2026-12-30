"""Search Console collector: thin request functions and pure builders.

Only the ``google*`` client libraries are used for HTTP here; they are imported
inside functions. What the API offers is taken from
reference/search-engine-rules.md and the research notes: the generative-AI
scope has no query and no position, hourly data needs dataState ``hourly_all``.
The exact request casing of the hourly and generative-AI fields was not run
against the live API.
"""

from __future__ import annotations

import hashlib
import json
from datetime import date, timedelta

from .. import credentials, envelope
from . import (BadInput, Unavailable, days, excluded_map, not_read, parse_day, reading,
               require_module, runs_dir, seven_day_sum, window)

SCOPE = "https://www.googleapis.com/auth/webmasters.readonly"
PACKAGES = "google-api-python-client google-auth"
PAGE_SIZE = 25_000
MAX_PAGES = 200
HOURLY_MAX_DAYS = 10
INSPECTIONS_PER_DAY = 2000  # reference/search-engine-rules.md, per site per day
DEFAULT_SAMPLE = 20         # engine choice when sources.url_inspection.sample_per_family is absent
QUOTA_FILE = "inspection-quota.json"
DEFAULT_ENVS = ("GSC_KEY_FILE", "GOOGLE_APPLICATION_CREDENTIALS")
CAPABILITIES = ("search_performance", "search_ai_performance", "url_inspection", "sitemaps_status")
SOURCE = "search-console-api"


# -- thin client -------------------------------------------------------------

def build_service(source: dict):
    """A read-only Search Console service from a service-account file or JSON."""
    name = source.get("credentials_env") or DEFAULT_ENVS[0]
    legacy = () if source.get("credentials_env") else DEFAULT_ENVS[1:]
    secret = credentials.get(name, legacy=legacy)
    if not secret:
        raise Unavailable(f"credential {name} is not set")
    accounts = require_module("google.oauth2.service_account", PACKAGES)
    discovery = require_module("googleapiclient.discovery", PACKAGES)
    try:
        if secret.lstrip().startswith("{"):
            creds = accounts.Credentials.from_service_account_info(json.loads(secret), scopes=[SCOPE])
        else:
            creds = accounts.Credentials.from_service_account_file(secret, scopes=[SCOPE])
        return discovery.build("searchconsole", "v1", credentials=creds, cache_discovery=False)
    except Exception as exc:  # library errors can echo the credential: keep the type only
        raise Unavailable(f"cannot use the credential named by {name} ({type(exc).__name__})") from None


def _execute(request) -> dict:
    try:
        return request.execute()
    except Exception as exc:
        status = getattr(getattr(exc, "resp", None), "status", None)
        detail = f"HTTP {status}" if status else type(exc).__name__
        raise Unavailable(f"Search Console request failed: {detail}") from None


def query(service, site: str, body: dict) -> list[dict]:
    """All rows of one search analytics query, paged until an empty answer."""
    rows: list[dict] = []
    for _ in range(MAX_PAGES):
        paged = {**body, "rowLimit": PAGE_SIZE, "startRow": len(rows)}
        batch = _execute(service.searchanalytics().query(siteUrl=site, body=paged)).get("rows", [])
        if not batch:
            return rows
        rows.extend(batch)
    raise Unavailable("search analytics paging did not end")


def inspect(service, site: str, url: str) -> dict:
    body = {"inspectionUrl": url, "siteUrl": site}
    return _execute(service.urlInspection().index().inspect(body=body)).get("inspectionResult", {})


def list_sitemaps(service, site: str) -> list[dict]:
    return _execute(service.sitemaps().list(siteUrl=site)).get("sitemap", [])


def property_of(contract, capability: str) -> str:
    """The property of this source, or the one search_performance declares."""
    for name in (capability, "search_performance"):
        value = (contract.source(name) or {}).get("property")
        if value:
            return value
    raise BadInput(f"sources.{capability}.property is not set")


# -- pure builders -----------------------------------------------------------

def _row(breakdown: str, raw: dict, names: tuple[str, ...], fields: tuple[str, ...], **fixed) -> dict:
    keys = raw.get("keys") or []
    row = {"breakdown": breakdown, **fixed, **dict(zip(names, keys))}
    for field in fields:
        row[field] = raw.get(field)
    return row


def _daily(raw: list[dict], field: str) -> dict[date, float | None]:
    found = {}
    for item in raw:
        day = parse_day((item.get("keys") or [""])[0])
        if day:
            found[day] = item.get(field)
    return found


def build_performance(raw: dict, start: date, end: date, excluded: dict[str, str]) -> dict:
    """``raw``: {"date": rows, "page": rows keyed (date, page), "branded"?, "non_branded"?}."""
    fields = ("clicks", "impressions", "ctr", "position")
    rows = [_row("date", r, ("date",), fields) for r in raw.get("date", [])]
    rows += [_row("page", r, ("date", "page"), fields) for r in raw.get("page", [])]
    for segment in ("branded", "non_branded"):
        rows += [_row(segment, r, ("date",), fields) for r in raw.get(segment, [])]
    caveats = ["dates are Pacific Time; final data only",
               "page rows are top rows only; totals come from the date-only query"]
    if "branded" in raw:
        caveats.append("branded split filters on the contract's brand terms; "
                       "filtered totals leave out anonymized queries")
    clicks = _daily(raw.get("date", []), "clicks")
    summary, through = {}, max(clicks, default=None)
    for column, field in (("google_clicks_7d", "clicks"), ("google_impressions_7d", "impressions")):
        if through is None:
            summary[column] = not_read("the API returned no data")
            continue
        summary[column], notes = seven_day_sum(_daily(raw["date"], field), through, start, excluded,
                                               require_all=False)
        caveats += [n for n in notes if n not in caveats]
    summary["google_data_date"] = (envelope.value(through.isoformat()) if through
                                   else not_read("the API returned no data"))
    caveats += _excluded_note(excluded, start, end, caveats)
    return reading("search_performance", rows, source=SOURCE, access="api", window=window(start, end),
                   data_through=through and through.isoformat(), caveats=caveats, summary=summary,
                   status="ok" if through else "partial")


def _excluded_note(excluded: dict[str, str], start: date, end: date, caveats: list[str]) -> list[str]:
    listed = [f"{d.isoformat()} ({excluded[d.isoformat()]})" for d in days(start, end)
              if d.isoformat() in excluded]
    return [f"days listed as excluded in this window: {', '.join(listed)}"] if listed else []


def build_ai(raw: dict, start: date, end: date, excluded: dict[str, str]) -> dict:
    """``raw``: {"anchor": overall date rows, "date": AI rows, "page": AI (date, page) rows}.

    The data date comes from the overall report, because the generative-AI scope
    returns no row for a day without impressions.
    """
    fields = ("clicks", "impressions", "ctr")
    rows = [_row("date", r, ("date",), fields) for r in raw.get("date", [])]
    rows += [_row("page", r, ("date", "page"), fields) for r in raw.get("page", [])]
    caveats = ["generative-AI scope: no query and no position", "history starts 2026-05-18"]
    through = max(_daily(raw.get("anchor", []), "impressions"), default=None)
    summary = {}
    for column, field in (("google_ai_clicks_7d", "clicks"),
                          ("google_ai_impressions_7d", "impressions")):
        if through is None:
            summary[column] = not_read("the API returned no data")
            continue
        summary[column], notes = seven_day_sum(_daily(raw.get("date", []), field), through, start,
                                               excluded, require_all=False)
        caveats += [n for n in notes if n not in caveats]
    caveats += _excluded_note(excluded, start, end, caveats)
    return reading("search_ai_performance", rows, source=SOURCE, access="api",
                   window=window(start, end), data_through=through and through.isoformat(),
                   caveats=caveats, summary=summary, status="ok" if rows else "partial")


def build_hourly(raw: list[dict], start: date, end: date) -> dict:
    fields = ("clicks", "impressions", "ctr", "position")
    rows = [_row("hour", r, ("hour",), fields) for r in raw]
    return reading("search_performance", rows, source=SOURCE, access="api", window=window(start, end),
                   caveats=["hourly data includes incomplete hours; never used for 7-day sums"],
                   status="ok" if rows else "partial")


def sample_urls(urls_by_family: dict[str, list[str]], per_family: int, seed: str,
                budget: int) -> dict[str, list[str]]:
    """A repeatable sample per family that stays inside ``budget`` inspections."""
    chosen: dict[str, list[str]] = {}
    share = min(per_family, budget // max(len(urls_by_family), 1))
    for family, urls in sorted(urls_by_family.items()):
        ordered = sorted(set(urls), key=lambda u: hashlib.sha256(f"{seed} {u}".encode()).hexdigest())
        if share > 0 and ordered:
            chosen[family] = ordered[:share]
    return chosen


def build_inspection(results: list[tuple[str, str, dict | str]], listed: dict[str, int]) -> dict:
    """``results``: (family, url, inspectionResult or an error text)."""
    rows, good, hits = [], {}, {}
    for family, url, result in results:
        if isinstance(result, str):
            rows.append({"url": url, "family": family, "indexed": None, "error": result})
            continue
        status = result.get("indexStatusResult", {})
        rich = result.get("richResultsResult") or {}
        types = sorted({item["richResultType"] for item in rich.get("detectedItems") or []
                        if item.get("richResultType")})
        indexed = status["verdict"] == "PASS" if status.get("verdict") else None
        if indexed is not None:
            good[family] = good.get(family, 0) + 1
            hits[family] = hits.get(family, 0) + indexed
        rows.append({
            "url": url, "family": family, "indexed": indexed, "verdict": status.get("verdict"),
            "coverage_state": status.get("coverageState"), "last_crawl": status.get("lastCrawlTime"),
            "robots_txt_state": status.get("robotsTxtState"),
            "indexing_state": status.get("indexingState"),
            "page_fetch_state": status.get("pageFetchState"),
            "google_canonical": status.get("googleCanonical"),
            "user_canonical": status.get("userCanonical"),
            "rich_results_verdict": rich.get("verdict"),
            "rich_result_types": types if rich else None,
        })
    summary = {}
    for family in sorted({f for f, _, _ in results}):
        n = good.get(family, 0)
        summary[f"indexed_sample.{family}"] = (
            envelope.value(round(hits[family] / n, 4), "sampled", n=n) if n
            else not_read("no inspection answered"))
    caveats = [f"sample of {good.get(f, 0)} of {listed.get(f, 0)} known {f} URLs; "
               "the value is the indexed share of the sample" for f in sorted(listed)]
    complete = all("error" not in r for r in rows)
    return reading("url_inspection", rows, source=SOURCE, access="api", caveats=caveats,
                   summary=summary, status="ok" if complete and rows else "partial")


def build_sitemaps(raw: list[dict]) -> dict:
    def count(value):
        return int(value) if str(value).isdigit() else None

    rows = []
    for item in raw:
        submitted = [count(c.get("submitted")) for c in item.get("contents", [])]
        rows.append({
            "sitemap": item.get("path"), "last_submitted": item.get("lastSubmitted"),
            "last_downloaded": item.get("lastDownloaded"), "pending": item.get("isPending"),
            "errors": count(item.get("errors")), "warnings": count(item.get("warnings")),
            "submitted": sum(submitted) if submitted and None not in submitted else None,
        })
    return reading("sitemaps_status", rows, source=SOURCE, access="api", summary={},
                   status="ok" if rows else "partial",
                   caveats=[] if rows else ["the API lists no sitemap"])


# -- orchestration -----------------------------------------------------------

def _terms_regex(terms: list[str]) -> str:
    special = set("\\.^$*+?()[]{}|")
    escaped = ("".join("\\" + c if c in special else c for c in t) for t in terms)
    return "(?i)(" + "|".join(escaped) + ")"


def fetch_performance(service, site: str, source: dict, start: date, end: date,
                      search_type: str) -> dict:
    base = {"startDate": start.isoformat(), "endDate": end.isoformat(), "type": search_type}
    raw = {"date": query(service, site, {**base, "dimensions": ["date"]}), "page": []}
    for day in days(start, end):  # day by day keeps more rows
        body = {**base, "startDate": day.isoformat(), "endDate": day.isoformat(),
                "dimensions": ["date", "page"]}
        raw["page"] += query(service, site, body)
    terms = [t for t in source.get("brand_terms") or [] if isinstance(t, str) and t.strip()]
    if terms:
        for segment, operator in (("branded", "includingRegex"), ("non_branded", "excludingRegex")):
            rule = {"dimension": "query", "operator": operator, "expression": _terms_regex(terms)}
            body = {**base, "dimensions": ["date"], "dimensionFilterGroups": [{"filters": [rule]}]}
            raw[segment] = query(service, site, body)
    return raw


def fetch_ai(service, site: str, start: date, end: date, search_type: str) -> dict:
    base = {"startDate": start.isoformat(), "endDate": end.isoformat(), "type": search_type}
    ai = {**base, "scope": "generativeAi"}
    return {"anchor": query(service, site, {**base, "dimensions": ["date"]}),
            "date": query(service, site, {**ai, "dimensions": ["date"]}),
            "page": query(service, site, {**ai, "dimensions": ["date", "page"]})}


def known_urls(contract, urls_file: str | None) -> dict[str, list[str]]:
    """URLs by family, from ``--urls`` or from the site's sitemaps."""
    if urls_file:
        try:
            with open(urls_file, encoding="utf-8") as handle:
                found = [line.strip() for line in handle if line.strip()]
        except (OSError, UnicodeError) as exc:
            raise BadInput(f"cannot read {urls_file}: {type(exc).__name__}") from None
    else:
        found = _sitemap_urls(contract)
    grouped: dict[str, list[str]] = {}
    for url in found:
        family = contract.family_for(url)
        if family:
            grouped.setdefault(family.id, []).append(url)
    return grouped


def _sitemap_urls(contract) -> list[str]:
    try:
        from .. import sitemaps
    except ImportError:
        raise Unavailable("sitemap reader is not available; pass --urls FILE") from None
    from ..fetch import FetchError, FetchPolicy, FetchRefused, fetch

    policy = FetchPolicy.from_contract(contract)

    def get(url: str) -> bytes:
        try:
            answer = fetch(url, policy)
        except (FetchError, FetchRefused) as exc:
            raise OSError(str(exc)) from None
        if answer.status != 200:
            raise OSError(f"HTTP {answer.status}")
        return answer.body

    names = ["/sitemap.xml"] + [f.sitemap for f in contract.families
                                if f.sitemap and "{" not in f.sitemap]
    urls: list[str] = []
    for name in dict.fromkeys(names):
        address = name if "://" in name else contract.url.rstrip("/") + "/" + name.lstrip("/")
        urls += [entry.loc for entry in sitemaps.read(address, get).urls]
    if not urls:
        raise Unavailable("no URL found in the sitemaps; pass --urls FILE")
    return urls


def _inspections_used(contract, today: str) -> tuple[dict, int]:
    path = runs_dir(contract) / QUOTA_FILE
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        return data, int(data.get(today, 0))
    except (ValueError, AttributeError, TypeError):
        raise BadInput(f"{path} is not a map of date to count") from None


def _stable_sample(resolved, per_family: int, budget: int
                   ) -> tuple[dict[str, list[str]], dict[str, int]]:
    """({family: URLs}, {family: listed URLs}) from ``families.sample``.

    Members stay the same from run to run, so the indexed share is one series.
    """
    from .. import families

    contract = resolved.contract
    share = min(per_family, budget // max(len(contract.families), 1))
    chosen: dict[str, list[str]] = {}
    listed: dict[str, int] = {}
    if share < 1:
        return chosen, listed
    found = families.listing(contract)
    for family in contract.families:
        try:
            picked = families.sample(resolved, family.id, share, listed=found)
        except Unavailable:
            continue  # no URL of this family is listed
        chosen[family.id], listed[family.id] = picked["urls"], picked["listed"]
    if not chosen:
        raise Unavailable("no URL of a family found in the sitemaps; pass --urls FILE")
    return chosen, listed


def pull_inspection(resolved, service, *, run_date: str, today: str, urls_file: str | None) -> dict:
    contract = resolved.contract
    source = contract.source("url_inspection") or {}
    site = property_of(contract, "url_inspection")
    per_family = source.get("sample_per_family") or DEFAULT_SAMPLE
    ledger, used = _inspections_used(contract, today)
    budget = INSPECTIONS_PER_DAY - used
    if urls_file:
        grouped = known_urls(contract, urls_file)
        if not grouped:
            raise Unavailable("no known URL matches a family")
        chosen = sample_urls(grouped, per_family, run_date, budget)
        listed = {f: len(set(grouped[f])) for f in chosen}
    else:
        chosen, listed = _stable_sample(resolved, per_family, budget)
    if not chosen:
        raise Unavailable("the daily URL Inspection quota is used up")
    results: list[tuple[str, str, dict | str]] = []
    stopped = ""
    for family, url in ((f, u) for f, urls in chosen.items() for u in urls):
        if stopped:
            results.append((family, url, "not inspected: " + stopped))
            continue
        used += 1
        try:
            results.append((family, url, inspect(service, site, url)))
        except Unavailable as exc:
            results.append((family, url, str(exc)))
            if "429" in str(exc):
                stopped = str(exc)
    folder = runs_dir(contract)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / QUOTA_FILE).write_text(json.dumps({**ledger, today: used}) + "\n", encoding="utf-8")
    return build_inspection(results, listed)


def pull(resolved, capability: str, *, start: date, end: date, run_date: str, today: str,
         urls_file: str | None = None, search_type: str = "web", hourly: bool = False) -> dict:
    """Request one capability through the API and build its reading."""
    contract = resolved.contract
    source = contract.source(capability) or {}
    site = property_of(contract, capability)
    service = build_service(source)
    if capability == "url_inspection":
        return pull_inspection(resolved, service, run_date=run_date, today=today, urls_file=urls_file)
    if capability == "sitemaps_status":
        return build_sitemaps(list_sitemaps(service, site))
    excluded = excluded_map(contract)
    if hourly:
        if capability != "search_performance":
            raise BadInput("--hourly applies to search_performance only")
        start = max(start, end - timedelta(days=HOURLY_MAX_DAYS - 1))
        body = {"startDate": start.isoformat(), "endDate": end.isoformat(), "type": search_type,
                "dimensions": ["hour"], "dataState": "hourly_all"}
        return build_hourly(query(service, site, body), start, end)
    if capability == "search_ai_performance":
        return build_ai(fetch_ai(service, site, start, end, search_type), start, end, excluded)
    raw = fetch_performance(service, site, source, start, end, search_type)
    return build_performance(raw, start, end, excluded)
