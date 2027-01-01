"""Market data beyond the audit: content research, link value, suggestions and context.

Everything here is an estimate of the data service. It ranks, warns, explains and
proposes; it never enters a verdict, a gate, a statistics figure or an alarm.
The one refusal, a second page for a search a page already ranks for, has an
override that is recorded.
"""

from __future__ import annotations

import calendar
from urllib.parse import urljoin, urlsplit

from . import live, market, runstore

NEAR_FIRST_PAGE = (4, 15)
LINKS_SUGGESTED = 3
SEASON_STEP = 0.10        # a month this far from the average is worth a line
NOT_CHECKED = "link value not checked"
NEW_PAGE_FILE = "checks/new-page.json"


def norm(text: str) -> str:
    return " ".join(str(text).split()).casefold()


def _reading(contract, capability: str, run_date: str) -> dict | None:
    if capability not in market.declared(contract):
        return None
    return market.latest(contract, capability, run_date)


def _rows(env: dict | None, kind: str) -> list[dict]:
    return [r for r in (env or {}).get("rows", []) if r.get("kind") == kind]


def _canonical(contract, url: str) -> str:
    return live.canonical_form(urljoin(contract.url.rstrip("/") + "/", url))


def own_ranked(contract, run_date: str) -> tuple[list[dict], dict | None]:
    """The site's ranked searches, and the reading they come from."""
    env = _reading(contract, "market_keywords", run_date)
    return market._own(env, "ranked", contract), env


# -- research of one target search --------------------------------------------

def serp_readings(contract, run_date: str) -> dict[str, dict]:
    """The newest research reading per target search."""
    found: dict[str, dict] = {}
    if "market_serp" not in market.declared(contract):
        return found
    for day in market._runs(contract):
        if day > run_date:
            continue
        for name, env in runstore.list_readings(contract, day).items():
            if name.partition(".")[0] == "market_serp" and env.get("target"):
                found.setdefault(norm(env["target"]), {**env, "run_date": day})
    return found


def keyword_info(contract, run_date: str) -> dict[str, dict]:
    """What the readings say about a search: parent topic, intents, difficulty, months."""
    found: dict[str, dict] = {}
    ranks = _reading(contract, "market_ranks", run_date)
    for row in _rows(ranks, "tracked"):
        if row.get("ai_answer") is not None:
            found.setdefault(norm(row["keyword"]), {})["ai_answer"] = row["ai_answer"]
    rows, _ = own_ranked(contract, run_date)
    for row in rows:
        if row.get("difficulty") is not None:
            found.setdefault(norm(row["keyword"]), {})["difficulty"] = row["difficulty"]
    for env in serp_readings(contract, run_date).values():
        shown = any(r.get("in_ai_answer") for r in _rows(env, "result"))
        target = found.setdefault(norm(env["target"]), {})
        if shown:
            target["ai_answer"] = True
        for row in _rows(env, "keyword"):
            entry = found.setdefault(norm(row["keyword"]), {})
            entry.update({k: row[k] for k in ("parent_topic", "intents", "difficulty", "volume",
                                              "monthly") if row.get(k) is not None})
    return found


def new_page_check(contract, run_date: str, target: str) -> dict:
    """Does a page of the site already rank for the search or for its parent topic?"""
    rows, env = own_ranked(contract, run_date)
    if env is None:
        return {"state": "not_checked", "reason": "no market_keywords reading"}
    if not rows and env.get("totals", {}).get("keywords") != 0:
        return {"state": "not_checked", "reason": "the reading lists no ranked search of the site"}
    parent = keyword_info(contract, run_date).get(norm(target), {}).get("parent_topic")
    wanted = [norm(target)] + ([norm(parent)] if parent else [])
    for keyword in wanted:
        hits = [r for r in rows if norm(r["keyword"]) == keyword and r.get("url")]
        if hits:
            best = min(hits, key=lambda r: r.get("position") or 10_000)
            return {"state": "ranks", "page": best["url"], "keyword": best["keyword"],
                    "position": best.get("position"), "data_date": env.get("data_through")}
    return {"state": "clear", "data_date": env.get("data_through")}


def guard_new_page(contract, run_date: str, target: str, reason: str | None) -> tuple[bool, str]:
    """(allowed, line). An override is recorded in the run folder."""
    found = new_page_check(contract, run_date, target)
    if found["state"] == "not_checked":
        return True, f"new page check: not checked ({found['reason']})"
    if found["state"] == "clear":
        return True, (f"new page check: no page of the site ranks for this search or its parent "
                      f"topic (estimate, data {found['data_date']})")
    place = found["position"] if found["position"] is not None else "not read"
    what = (f"{found['page']} already ranks for \"{found['keyword']}\" (position {place}, "
            f"estimate, data {found['data_date']})")
    if not (reason or "").strip():
        return False, (f"new page check: refused: {what}; improve that page, or say why a second "
                       "one is right with --new-page-anyway \"reason\"")
    document = runstore.load_json(contract, run_date, NEW_PAGE_FILE) or {"overrides": []}
    document["overrides"].append({"target": target, "existing_page": found["page"],
                                  "reason": reason.strip(), "date": run_date})
    runstore.save_json(contract, run_date, NEW_PAGE_FILE, document)
    return True, f"new page check: overridden ({reason.strip()}), recorded; {what}"


def _problem_urls(contract, run_date: str) -> set[str]:
    document = market._list_of(contract, run_date, "page_problems") or {}
    return {_canonical(contract, r["url"]) for r in document.get("rows", [])}


def link_sources(contract, run_date: str, family: str) -> list[dict]:
    """The family's most-linked pages with no known problem, as suggestions."""
    env = _reading(contract, "market_links", run_date)
    bad = _problem_urls(contract, run_date)
    rows = [r for r in _rows(env, "linked_page") if r.get("linking_domains")
            and _canonical(contract, r["url"]) not in bad
            and getattr(contract.family_for(r["url"]), "id", None) == family]
    rows.sort(key=lambda r: (-r["linking_domains"], r["url"]))
    return rows[:LINKS_SUGGESTED]


def brief_research(contract, run_date: str, target: str, family: str) -> str:
    """The research part of a content brief; empty when nothing was declared."""
    if not market.declared(contract):
        return ""
    lines = ["", "## Search research (market data estimates)", ""]
    env = serp_readings(contract, run_date).get(norm(target))
    if env is None:
        lines.append("Not read: there is no market_serp reading for this search.")
    else:
        lines.append(f"Data {env.get('data_through')}. Candidates, not requirements.")
        for row in _rows(env, "keyword"):
            if norm(row["keyword"]) != norm(target):
                continue
            lines.append("Search: " + ", ".join(
                f"{k.replace('_', ' ')} {row[k]}" for k in
                ("volume", "difficulty", "parent_topic", "traffic_potential") if k in row))
        questions = sorted(_rows(env, "question"), key=lambda r: -(r.get("volume") or 0))
        if questions:
            lines += ["", "Candidate sections (real questions):"]
            lines += [f"- {r['question']}" for r in questions[:15]]
        results = sorted(_rows(env, "result"), key=lambda r: r["position"])[:10]
        if results:
            lines += ["", "What ranks now (the kind of page):"]
            lines += [f"- {r['position']}. {r.get('result_type') or 'type not read'}: {r['host']}"
                      + (" (in the AI answer)" if r.get("in_ai_answer") else "")
                      for r in results]
        sources = sorted(_rows(env, "ai_source"), key=lambda r: -(r.get("citations") or 0))
        if sources:
            lines += ["", "Sources AI answers use, which this page has to be better than:"]
            lines += [f"- {r['host']} ({r['citations']})" for r in sources[:10]]
    links = link_sources(contract, run_date, family)
    if links:
        lines += ["", "Link to the new text from (suggestions: most-linked pages of the family):"]
        lines += [f"- {r['url']} ({r['linking_domains']} linking domains)" for r in links]
    return "\n".join(lines) + "\n"


# -- link value ----------------------------------------------------------------

def link_value(contract, run_date: str, urls: list[str] | None = None,
               families: list[str] | None = None) -> dict:
    """Which of these pages (or of these families) have links, rankings or AI citations.

    ``urls`` and ``families`` both None: every page the readings name.
    """
    links = _reading(contract, "market_links", run_date)
    ranked, keywords = own_ranked(contract, run_date)
    ai = _reading(contract, "market_ai", run_date)
    linked = _rows(links, "linked_page")
    cited = _rows(ai, "cited_page")
    if not (linked or ranked or cited):
        return {"checked": False, "pages": []}
    pages: dict[str, dict] = {}

    def page(url: str) -> dict:
        key = _canonical(contract, url)
        return pages.setdefault(key, {"url": key, "linking_domains": None, "searches": [],
                                      "ai_citations": None, "word": market.cited_word(ai)})

    for row in linked:
        if row.get("linking_domains"):
            page(row["url"])["linking_domains"] = row["linking_domains"]
    for row in ranked:
        if row.get("url"):
            page(row["url"])["searches"].append({"keyword": row["keyword"],
                                                 "position": row.get("position")})
    for row in cited:
        count = (row.get("citations") or 0) + (row.get("retrieved") or 0)
        if count:
            entry = page(row["url"])
            entry["ai_citations"] = (entry["ai_citations"] or 0) + count
    if urls is not None:
        wanted = {_canonical(contract, u) for u in urls}
        found = [p for key, p in pages.items() if key in wanted]
    elif families is not None:
        found = [p for p in pages.values()
                 if getattr(contract.family_for(p["url"]), "id", None) in families]
    else:
        found = list(pages.values())
    return {"checked": True,
            "pages": sorted(found, key=lambda p: (-(p["linking_domains"] or 0), p["url"]))}


def value_text(page: dict) -> str:
    parts = []
    if page["linking_domains"]:
        parts.append(f"{page['linking_domains']} linking domains")
    if page["searches"]:
        best = min((s["position"] for s in page["searches"] if s["position"]), default=None)
        parts.append(f"{len(page['searches'])} ranked searches"
                     + (f", best position {best}" if best else ""))
    if page["ai_citations"]:
        parts.append(f"AI {page['word']} {page['ai_citations']}")
    return ", ".join(parts)


def value_lines(found: dict) -> list[str]:
    if not found["checked"]:
        return [NOT_CHECKED]
    return [f"link value: {p['url']}: {value_text(p)} (estimate)" for p in found["pages"]]


# -- opportunity and query map -------------------------------------------------

def near_first_page(contract, run_date: str) -> list[dict]:
    """Ranked searches at positions 4 to 15, grouped by family and ranking URL."""
    rows, env = own_ranked(contract, run_date)
    low, high = NEAR_FIRST_PAGE
    found = [{"family": getattr(contract.family_for(r.get("url") or ""), "id", None)
              if r.get("url") else None, "url": r.get("url"), "keyword": r["keyword"],
              "position": r["position"], "volume": r.get("volume"), "state": "estimated",
              "data_date": env.get("data_through")}
             for r in rows if r.get("position") and low <= r["position"] <= high]
    return sorted(found, key=lambda r: (r["family"] or "~", r["url"] or "~",
                                        -(r["volume"] or 0), r["keyword"]))


def add_query_columns(resolved, run_date: str, rows: list[dict]) -> str | None:
    """parent_topic, intent, ai_answer, branded and out_of_reach on query map rows."""
    contract = resolved.contract
    if not market.declared(contract):
        return None
    info = keyword_info(contract, run_date)
    links = _reading(contract, "market_links", run_date)
    authority = (links or {}).get("totals", {}).get("authority")
    margin = resolved.effective["policy"]["market_difficulty_margin"]
    terms = [t.casefold() for t in
             (contract.source("search_performance") or {}).get("brand_terms") or []
             if isinstance(t, str) and t.strip()]
    for row in rows:
        entry = info.get(norm(row["query"]), {})
        difficulty = entry.get("difficulty")
        row["parent_topic"] = entry.get("parent_topic")
        row["intent"] = entry.get("intents")
        row["ai_answer"] = entry.get("ai_answer")
        row["branded"] = any(t in row["query"].casefold() for t in terms) if terms else None
        row["out_of_reach"] = None if difficulty is None or authority is None \
            else difficulty > authority + margin
    return (f"market columns (estimates): out_of_reach is difficulty above site authority "
            f"{authority if authority is not None else 'not read'} plus {margin}")


# -- context beside a verdict ---------------------------------------------------

def search_demand(contract, run_date: str, today: str) -> list[str]:
    month = int(today[5:7])
    out = []
    info = keyword_info(contract, run_date)
    for target in market.target_searches(contract):
        monthly = info.get(norm(target), {}).get("monthly") or []
        this = [m["volume"] for m in monthly if int(m["month"][5:7]) == month]
        if len({m["month"][5:7] for m in monthly}) < 12 or not this:
            continue
        average = sum(m["volume"] for m in monthly) / len(monthly)
        if not average:
            continue
        gap = (sum(this) / len(this) - average) / average
        if abs(gap) >= SEASON_STEP:
            out.append(f"context: search demand for \"{target}\" is usually "
                       f"{abs(gap):.0%} {'lower' if gap < 0 else 'higher'} in "
                       f"{calendar.month_name[month]} (estimate)")
    return out


def context_lines(contract, today: str) -> list[str]:
    """Shown beside a verdict; never part of it and never stored with it."""
    if not market.declared(contract):
        return []
    out = []
    env = _reading(contract, "market_ranks", today)
    wanted = {norm(t) for t in market.target_searches(contract)}
    old = market._previous(contract, "market_ranks", env) if env else None
    before = {norm(r["keyword"]): r for r in _rows(old, "tracked")}
    for row in _rows(env, "tracked"):
        key = norm(row["keyword"])
        if wanted and key not in wanted:
            continue
        mine, was = row.get("position"), row.get("previous_position")
        for rival in row.get("rivals", []):
            now, then = rival.get("position"), rival.get("previous_position")
            if now and mine and now < mine and (then is None or was is None or then >= was):
                out.append(f"context: {rival['host']} moved above the site for "
                           f"\"{row['keyword']}\" (estimate, data {env.get('data_through')})")
        if row.get("ai_answer") and before.get(key, {}).get("ai_answer") is False:
            out.append(f"context: an AI answer newly appears for \"{row['keyword']}\" "
                       f"(estimate, data {env.get('data_through')})")
    return out + search_demand(contract, today, today)


# -- GEO suggestions -----------------------------------------------------------

def panel_suggestions(contract, run_date: str) -> list[dict] | None:
    """Questions where a named competitor is cited and the site is not."""
    env = _reading(contract, "market_ai", run_date)
    if not _rows(env, "answer"):
        return None
    found: dict[str, dict] = {}
    site = {norm(r["question"]) for r in _rows(env, "answer") if r["site_cited"]}
    for row in _rows(env, "answer"):
        key = norm(row["question"])
        if key in site or not row["competitors"]:
            continue
        entry = found.setdefault(key, {"question": row["question"], "competitors": set(),
                                       "assistants": set(), "data_date": env.get("data_through")})
        entry["competitors"].update(row["competitors"])
        if row.get("assistant"):
            entry["assistants"].add(row["assistant"])
    rows = [{**e, "competitors": sorted(e["competitors"]), "assistants": sorted(e["assistants"])}
            for e in found.values()]
    return sorted(rows, key=lambda r: (-len(r["competitors"]), r["question"]))


def listing_candidates(contract, run_date: str) -> list[dict]:
    """Hosts AI answers cite for the project's topics; never contacted by the engine."""
    rows: dict[str, dict] = {}
    envs = list(serp_readings(contract, run_date).values())
    ai = _reading(contract, "market_ai", run_date)
    for env, kind in [(e, "ai_source") for e in envs] + [(ai, "cited_domain")]:
        for row in _rows(env, kind):
            host = row["host"].lower().removeprefix("www.")
            if any(host == h.lower().removeprefix("www.") for h in
                   [*contract.hosts, *contract.market.get("competitors", [])]):
                continue
            entry = rows.setdefault(host, {"host": host, "citations": 0, "state": "estimated",
                                           "data_date": env.get("data_through")})
            entry["citations"] += row.get("citations") or 0
    return sorted(rows.values(), key=lambda r: (-r["citations"], r["host"]))


def rewrite_candidates(contract, run_date: str) -> list[dict]:
    """Pages assistants retrieved and did not cite, when the reading separates the two."""
    env = _reading(contract, "market_ai", run_date)
    rows = [{"url": r["url"], "retrieved": r["retrieved"], "assistant": r.get("assistant"),
             "data_date": env.get("data_through")}
            for r in _rows(env, "cited_page") if r.get("retrieved") and r.get("citations") == 0]
    return sorted(rows, key=lambda r: (-r["retrieved"], r["url"]))


# -- console, daily and doctor -------------------------------------------------

def order_by_links(contract, run_date: str, urls: list[str]) -> list[dict]:
    """The given order, with linking domains (most first) as the only change."""
    env = _reading(contract, "market_links", run_date)
    known = {_canonical(contract, r["url"]): r["linking_domains"]
             for r in _rows(env, "linked_page") if r.get("linking_domains") is not None}
    rows = [{"url": u, "linking_domains": known.get(_canonical(contract, u))} for u in urls]
    return sorted(rows, key=lambda r: -(r["linking_domains"] or 0))


def crawl_line(contract, today: str) -> str | None:
    """One line when a crawl finished since the reading before."""
    env = _reading(contract, "market_crawl", today)
    if not env or env["run_date"] != today:
        return None
    old = market._previous(contract, "market_crawl", env)
    if old and old.get("data_through") == env.get("data_through"):
        return None
    score = env.get("totals", {}).get("health_score")
    before = (old or {}).get("totals", {}).get("health_score")
    text = f"the data service finished a crawl, data {env.get('data_through')}: score "
    text += "not read" if score is None else f"{score:g}"
    if score is not None and before is not None:
        text += f" (change {score - before:+g})"
    return text + (f"; {market.UNRELIABLE} for whole-site counts" if market.capped(env) else "")
