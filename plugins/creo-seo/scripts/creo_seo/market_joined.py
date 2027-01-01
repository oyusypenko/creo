"""Checks that join market data with what the engine measures itself.

The service says which pages are linked, ranked or cited; whether such a page
can be used is what the engine's own fetch, robots.txt and the contract's index
policy say. A page the engine could not read is never reported either way.
"""

from __future__ import annotations

from datetime import date
from urllib.parse import urljoin, urlsplit

from . import families as families_module
from . import index_policy, live, robots, runstore
from .collectors import BadInput, Unavailable
from .fetch import FetchError, FetchRefused

PAGE_CAP = 50            # pages fetched a run, by each of the two page checks
MANY_PAGES = 10          # listed pages from which a family without presence is a finding
SAMPLE_URLS = 3
EXCLUDED = ("noindex", "gone")
AGENT = "Googlebot"


def _path(url: str) -> str:
    parts = urlsplit(url)
    return (parts.path or "/") + (f"?{parts.query}" if parts.query else "")


def _family(contract, url: str) -> str | None:
    found = contract.family_for(url)
    return found.id if found else None


def _count(value) -> int:
    return value if isinstance(value, int) else 0


# -- what the service shows --------------------------------------------------

def shown_pages(contract, readings: dict, own) -> dict[str, dict]:
    """{canonical url: url, linking_domains, ranked, cited} of the site's own pages."""
    found: dict[str, dict] = {}

    def entry(url: str) -> dict:
        return found.setdefault(live.canonical_form(url), {
            "url": url, "linking_domains": None, "ranked": 0, "cited": False, "citations": 0})

    for row in (readings.get("market_links") or {}).get("rows", []):
        if row.get("kind") == "linked_page":
            entry(row["url"])["linking_domains"] = row.get("linking_domains") or 0
    keywords = readings.get("market_keywords")
    for row in own(keywords, "ranked", contract) + own(keywords, "top_page", contract):
        url = row.get("url")
        if url and any(urlsplit(url).hostname == h.lower() for h in contract.hosts):
            entry(url)["ranked"] += 1
    for row in (readings.get("market_ai") or {}).get("rows", []):
        if row.get("kind") == "cited_page" and row.get("citations") != 0:
            item = entry(row["url"])
            item["cited"] = True
            item["citations"] += _count(row.get("citations"))
    return found


def _how_shown(item: dict) -> str:
    parts = []
    if item["linking_domains"]:
        parts.append(f"{item['linking_domains']} linking domain(s)")
    if item["ranked"]:
        parts.append("shown as ranking")
    if item["cited"]:
        parts.append("shown as cited by AI assistants")
    return ", ".join(parts) or "listed by the service"


# -- what the engine reads itself --------------------------------------------

class Reader:
    """Pages, robots rules and the index policy, each read once."""

    def __init__(self, resolved, view, run_date: str) -> None:
        self.resolved, self.contract, self.view = resolved, resolved.contract, view
        self.run_date = run_date
        self._pages: dict[str, dict | None] = {}
        self._rules = False
        self.policy_problem: str | None = None

    def rules(self):
        if self._rules is False:
            try:
                response = live.get(urljoin(self.view.public_origin + "/", "robots.txt"),
                                    self.view)[0]
                self._rules = (robots.parse(response.text())
                               if response.status == 200 else None)
            except (FetchRefused, FetchError):
                self._rules = None
        return self._rules

    def intended(self, urls: list[str]) -> dict[str, str]:
        """{canonical url: intention} of the index policy; empty when it is not read."""
        if not urls:
            return {}
        try:
            env = index_policy.intentions(self.resolved, urls, today=self.run_date)
        except (Unavailable, BadInput) as exc:
            self.policy_problem = str(exc)
            return {}
        return {live.canonical_form(r["url"]): r.get("intended") for r in env["rows"]}

    def page(self, url: str) -> dict | None:
        """{status, problems: [(level, text)]}; None when the page was not read."""
        key = live.canonical_form(url)
        if key in self._pages:
            return self._pages[key]
        facts = live.page_facts(url, self.view.policy, view=self.view)
        if facts.get("state") == "not_read" or facts.get("status") == 429:
            self._pages[key] = None
            return None
        status, hops = facts["status"], len(facts.get("chain") or [])
        problems = []
        if hops > 1:
            problems.append(("warn", f"redirects through {hops} hops"))
        if status in (401, 403):
            problems.append(("fail", f"is behind a gate (HTTP {status})"))
        elif status >= 400:
            problems.append(("fail", f"answers {status}"))
        elif status == 200:
            if live.noindex_sources(facts):
                problems.append(("fail", "carries noindex"))
            canonical = facts.get("canonical")
            if canonical and live.canonical_form(canonical) != live.canonical_form(
                    facts["final_url"]):
                problems.append(("fail", f"has its canonical pointing at {canonical}"))
        rules = self.rules()
        if rules is not None and not rules.is_allowed(AGENT, _path(url)):
            problems.append(("fail", "is blocked by the robots rules"))
        self._pages[key] = {"status": status, "problems": problems}
        return self._pages[key]


def _worst(problems: list) -> str:
    return "fail" if any(level == "fail" for level, _ in problems) else "warn"


def _judge(check: str, items: list[dict], reader: Reader, out, rows: dict, what: str) -> None:
    """Fetch ``items`` (up to the cap) and report every one that cannot be used."""
    unread = 0
    for item in items[:PAGE_CAP]:
        found = reader.page(item["url"])
        if found is None:
            unread += 1
            continue
        if not found["problems"]:
            continue
        texts = [text for _, text in found["problems"]]
        out.add(check, _worst(found["problems"]),
                f"a page that {what} {'; '.join(texts)} ({_how_shown(item)}, as the service "
                "shows it)", item["url"], state="measured",
                family=_family(reader.contract, item["url"]))
        rows[item["url"]] = {**item, "family": _family(reader.contract, item["url"]),
                             "status": found["status"], "problems": texts}
    out.passed(check)
    if len(items) > PAGE_CAP:
        out.notes.append(f"{check}: {len(items) - PAGE_CAP} page(s) were not checked (cap "
                         f"{PAGE_CAP} a run)")
    if unread:
        out.notes.append(f"{check}: {unread} page(s) could not be fetched: not judged")
        if unread == len(items[:PAGE_CAP]):
            out.judged.remove(check)
            out.unread(check, f"{unread} page(s) could not be fetched")


def page_checks(resolved, run_date: str, view, readings: dict, dead: list[dict] | None, own,
                out) -> list[dict] | None:
    """Link value lost, unusable ranking or cited pages, and index policy against reality."""
    contract = resolved.contract
    shown = shown_pages(contract, readings, own)
    linked_known = _section(readings.get("market_links"), "linked_page", "linked_pages")
    seen_known = (_section(readings.get("market_ai"), "cited_page", "cited_pages")
                  or any(v["ranked"] for v in shown.values()))
    reader = Reader(resolved, view, run_date)
    intended = reader.intended([v["url"] for v in shown.values()])
    excluded = {k for k, v in intended.items() if v in EXCLUDED}
    confirmed = {live.canonical_form(r["url"]) for r in dead or [] if r["confirmed"]}
    rows: dict[str, dict] = {}

    linked = sorted((v for k, v in shown.items()
                     if v["linking_domains"] and k not in excluded and k not in confirmed),
                    key=lambda v: (-v["linking_domains"], v["url"]))
    if linked_known:
        _judge("market_link_value", linked, reader, out, rows, "other sites link to")
    else:
        out.unread("market_link_value", "no list of the most-linked pages in a market_links "
                                        "reading of the last 35 days")
    taken = {live.canonical_form(u) for u in rows}
    seen = sorted((v for k, v in shown.items()
                   if (v["ranked"] or v["cited"]) and k not in excluded | taken | confirmed),
                  key=lambda v: (-v["citations"], -v["ranked"], v["url"]))
    if seen_known:
        _judge("market_page_problems", seen, reader, out, rows, "ranks or is cited")
    else:
        out.unread("market_page_problems", "no cited pages and no ranked pages with an address "
                                           "in a reading of the last 35 days")

    check = "market_policy"
    if not shown:
        out.unread(check, "no reading names a page of the site")
    elif reader.policy_problem:
        out.unread(check, f"the index policy was not read: {reader.policy_problem}")
        out.notes.append("the index policy was not read: a page it excludes on purpose may be "
                         "reported as unusable")
    else:
        out.passed(check)
        groups: dict[tuple, list[dict]] = {}
        for key in sorted(excluded & set(shown)):
            item = shown[key]
            groups.setdefault((_family(contract, item["url"]), intended[key]), []).append(item)
        for (family, intention), items in sorted(groups.items(), key=lambda g: str(g[0])):
            items.sort(key=lambda v: (-(v["linking_domains"] or 0), v["url"]))
            read = [reader.page(v["url"]) for v in items[:PAGE_CAP]]
            examples = ", ".join(f"{v['url']} ({_how_shown(v)})" for v in items[:SAMPLE_URLS])
            out.add(check, "warn", f"decision: {len(items)} page(s) the service shows ranking, "
                    f"linked or cited are marked {intention} by the index policy: keep the "
                    f"policy and redirect the value, or change the policy: {examples}",
                    items[0]["url"],
                    state="measured" if any(read) else "estimated", owner=True,
                    kind="decision", family=family)
            for item, found in zip(items, read):
                rows[item["url"]] = {**item, "family": family, "policy": intention,
                                     "status": found and found["status"], "problems": []}
    if not (linked_known or seen_known):
        return None
    return [rows[u] for u in sorted(rows)]


# -- families ----------------------------------------------------------------

def _section(env: dict | None, kind: str, total: str) -> bool:
    return env is not None and (any(r.get("kind") == kind for r in env.get("rows", []))
                                or env.get("totals", {}).get(total) == 0)


def family_table(resolved, run_date: str, readings: dict, inspection: dict | None, own,
                 base: str | None = None) -> dict:
    """Per family: listed, indexed (sample), searches ranked, linking domains, cited pages.

    None is "not read", never zero.
    """
    contract = resolved.contract
    listing, why = None, None
    try:
        listing = families_module.listing(contract, base)
        if not listing.urls:
            listing, why = None, listing.problem
    except (Unavailable, FetchRefused, FetchError) as exc:
        why = str(exc)
    links = readings.get("market_links")
    keywords = readings.get("market_keywords")
    ai = readings.get("market_ai")
    ranked = [r for r in own(keywords, "ranked", contract) if r.get("url")]
    ranked_known = bool(ranked) or (keywords or {}).get("totals", {}).get("keywords") == 0
    linked_known = _section(links, "linked_page", "linked_pages")
    cited_known = _section(ai, "cited_page", "cited_pages")
    indexed = families_module.inspected(contract, inspection) if inspection else {}
    rows = []
    for family in contract.families:
        def mine(url: str) -> bool:
            return _family(contract, url) == family.id
        answered = [v for v in indexed.get(family.id, {}).values() if v is not None]
        rows.append({
            "family": family.id,
            "listed": None if listing is None else sum(map(mine, listing.urls)),
            "indexed": {"indexed": sum(answered), "sample": len(answered)} if answered else None,
            "ranked": len({r["keyword"] for r in ranked if mine(r["url"])})
            if ranked_known else None,
            "linking_domains": sum(r.get("linking_domains") or 0 for r in links["rows"]
                                   if r.get("kind") == "linked_page" and mine(r["url"]))
            if linked_known else None,
            "cited_pages": len({r["url"] for r in ai["rows"] if r.get("kind") == "cited_page"
                                and r.get("citations") != 0 and mine(r["url"])})
            if cited_known else None})
    partial = any((env or {}).get("row_limit_hit") for env in (links, keywords, ai))
    if (ai or {}).get("totals", {}).get("includes_retrieved"):
        for row in rows:
            row["includes_retrieved"] = True
    return {"rows": rows, "partial": partial, "listing_problem": why}


def presence_check(table: dict, out) -> None:
    check = "market_presence"
    rows = table["rows"]
    if not rows:
        return out.unread(check, table["listing_problem"] or "the contract has no page families")
    judged = [r for r in rows
              if None not in (r["listed"], r["ranked"], r["linking_domains"], r["cited_pages"])]
    if not judged:
        missing = table["listing_problem"] or ("the readings do not hold ranked pages, linked "
                                               "pages and cited pages")
        return out.unread(check, missing)
    out.passed(check)
    note = " in the rows read, which are partial" if table["partial"] else ""
    for row in judged:
        if row["listed"] >= MANY_PAGES and not (row["ranked"] or row["linking_domains"]
                                                or row["cited_pages"]):
            out.add(check, "warn", f"family {row['family']}: {row['listed']} pages listed in "
                    f"the sitemaps and none ranked, linked or cited{note} (estimate)",
                    f"market data, family {row['family']} (estimate)", family=row["family"])


def row_text(row: dict) -> str:
    def shown(value) -> str:
        return "not read" if value is None else str(value)
    indexed = row["indexed"]
    indexed = "not read" if indexed is None else f"{indexed['indexed']} of {indexed['sample']} sampled"
    return (f"listed {shown(row['listed'])}, indexed {indexed}, searches ranked "
            f"{shown(row['ranked'])}, linking domains {shown(row['linking_domains'])}, "
            f"{'AI pages cited or retrieved' if row.get('includes_retrieved') else 'AI-cited pages'} "
            f"{shown(row['cited_pages'])}")


# -- the service's crawl beside the engine's findings ------------------------

def second_opinion(contract, run_date: str, crawl: dict | None) -> list[dict] | None:
    from .market import capped, needs_whole_site
    issues = [r for r in (crawl or {}).get("rows", []) if r.get("kind") == "issue"
              and not (capped(crawl) and needs_whole_site(r["type"]))]
    if not issues:
        return None
    mine = []
    folder = runstore.run_dir(contract, run_date) / "checks"
    names = ["audit.json"] if (folder / "audit.json").is_file() else \
        sorted(p.name for p in folder.glob("audit.*.json"))
    for name in names:
        document = runstore.load_json(contract, run_date, f"checks/{name}") or {}
        mine += [{k: f.get(k) for k in ("catalog_id", "level", "family", "message", "evidence")}
                 for f in document.get("findings", []) if f.get("level") in ("fail", "warn")]
    return [{"service": [{"type": r["type"], "count": r["count"],
                          "severity": r.get("severity"), "urls": r.get("urls", [])}
                         for r in sorted(issues, key=lambda r: -r["count"])],
             "engine": mine, "engine_read": bool(names)}]


def age_days(run_date: str, data_date: str | None) -> int | None:
    try:
        return (date.fromisoformat(run_date) - date.fromisoformat(data_date)).days
    except (TypeError, ValueError):
        return None


GAINED_CAP = 20


def gained_links(contract, view, links: dict | None, out) -> None:
    """Pages that new links point to must answer and be indexable (measured)."""
    check = "market_gained_links"
    targets = list(dict.fromkeys(
        r["url"] for r in (links or {}).get("rows", [])
        if r.get("kind") == "linking_domain" and r.get("change") == "new" and r.get("url")))
    if not targets:
        if (links or {}).get("totals", {}).get("new_linking_domains") == 0:
            return out.passed(check)
        return out.unread(check, "the reading names no target page of a new link")
    unread = 0
    for url in targets[:GAINED_CAP]:
        facts = live.page_facts(url, view.policy, view=view)
        status, problem = facts.get("status"), None
        if facts.get("state") == "not_read" or status in (None, 429):
            unread += 1
            continue
        if status >= 400:
            problem = f"answers {status}"
        elif live.noindex_sources(facts):
            problem = "is marked noindex"
        if problem:
            out.add(check, "fail", f"a page that gained a link {problem}", url,
                    state="measured", family=getattr(contract.family_for(url), "id", None))
    if unread < len(targets[:GAINED_CAP]):
        out.passed(check)
    else:
        out.unread(check, f"{unread} page(s) could not be fetched")
    if len(targets) > GAINED_CAP:
        out.notes.append(f"{len(targets) - GAINED_CAP} pages with new links were not checked "
                         f"(cap {GAINED_CAP})")


def new_links(links: dict | None) -> list[dict] | None:
    """Linking domains gained since the reading before, without the flagged ones."""
    rows = [r for r in (links or {}).get("rows", []) if r.get("kind") == "linking_domain"
            and r.get("change") == "new" and not r.get("host") and not r.get("spam")]
    if not rows and (links or {}).get("totals", {}).get("new_linking_domains") != 0:
        return None
    return sorted(({"domain": r["domain"], "authority": r.get("authority"), "url": r.get("url")}
                   for r in rows), key=lambda r: (-(r["authority"] or 0), r["domain"]))


def lost_links(resolved, links: dict | None, out) -> list[dict] | None:
    """Lost linking domains above the authority threshold: the owner's list."""
    check = "market_lost_links"
    rows = [r for r in (links or {}).get("rows", [])
            if r.get("kind") == "linking_domain" and r.get("change") == "lost"]
    if not rows:
        if (links or {}).get("totals", {}).get("lost_linking_domains") == 0:
            out.passed(check)
            return []
        out.unread(check, "the reading lists no lost linking domain")
        return None
    floor = resolved.effective["policy"]["market_lost_link_authority"]
    listed = sorted(({"domain": r["domain"], "authority": r["authority"], "url": r.get("url"),
                      "action": "ask to restore"} for r in rows
                     if (r.get("authority") or 0) >= floor and not r.get("spam")),
                    key=lambda r: (-r["authority"], r["domain"]))
    if listed:
        out.add(check, "warn", f"{len(listed)} linking domain(s) of authority {floor} or more "
                "were lost (estimate): an ask-to-restore list for the owner in "
                "lists/lost-links.json; the engine sends nothing",
                "market data reading market_links", owner=True)
    else:
        out.passed(check)
    return listed
