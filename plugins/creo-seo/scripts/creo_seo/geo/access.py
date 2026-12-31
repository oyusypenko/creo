"""What AI agents get when they ask for a page.

For a sample of URLs per family the RAW HTML is fetched as each agent token of
the matrix. Edge rules that decide by address or signature cannot be seen this
way: the request comes from this machine with only the user-agent name changed.
"""

from __future__ import annotations

import re
from urllib.parse import urlsplit

from .. import htmlmeta, live, robots as robots_module, sitemaps
from ..crawl import read_robots
from ..fetch import FetchError, FetchRefused
from . import CLASSES, CONTROL_TOKENS, finding
from .integrity import read_html

CAVEAT = ("edge rules that decide by source address or request signature cannot be seen this "
          "way; confirm with crawler logs")
CONSOLE_SETTING = {"state": "not_read",
                   "reason": "the Search Console generative-AI setting is read in the console; "
                             "changing it is the owner's step"}
BASELINE_AGENT = "Mozilla/5.0 (compatible; creo-seo-baseline)"
_BLOCK_STATUS = (401, 403, 406, 429, 451, 503)
_CHALLENGE_TITLE = re.compile(r"just a moment|attention required|verify you are (a )?human|"
                              r"checking your browser|access denied", re.I)


def agent_string(token: str) -> str:
    return f"Mozilla/5.0 (compatible; {token}; +creo-seo check)"


def sample(urls: list[str], count: int) -> list[str]:
    ordered = sorted(urls)
    if count >= len(ordered):
        return ordered
    return [ordered[i * len(ordered) // count] for i in range(count)]


def sitemap_sample(contract, view, per_family: int) -> list[tuple[str, str | None]]:
    """(url, family) pairs spread over each family's sitemap URLs; the home page if none."""
    rules, _ = read_robots(view)
    roots = [view.to_public(s) for s in rules.sitemaps] or [view.public_origin + "/sitemap.xml"]

    def fetcher(url: str) -> bytes:
        try:
            response, _ = live.get(url, view, max_bytes=sitemaps.MAX_BYTES)
        except (FetchRefused, FetchError) as exc:
            raise sitemaps.SitemapFetchError(str(exc)) from None
        if response.status != 200:
            raise sitemaps.SitemapFetchError(f"HTTP {response.status}", response.status)
        return response.body

    found: dict[str, set[str]] = {}
    for root in roots:
        for entry in sitemaps.read(root, fetcher).urls:
            family = contract.family_for(entry.loc)
            if family and view.is_site(entry.loc):
                found.setdefault(family.id, set()).add(entry.loc)
    pairs = [(url, f.id) for f in contract.families for url in sample(list(found.get(f.id, ())),
                                                                      per_family)]
    return pairs or [(view.public_origin + "/", None)]


def _fetch(url: str, view, user_agent: str) -> dict:
    try:
        response, chain = live.get(url, view, user_agent=user_agent)
    except FetchRefused as exc:
        return {"answer": "not_read", "reason": exc.code, "status": None}
    except FetchError:
        return {"answer": "not_read", "reason": "network", "status": None}
    html = response.text()
    facts = htmlmeta.extract(html, view.to_public(response.final_url))
    return {"answer": classify(response.status, response.headers, facts.title), "reason": None,
            "status": response.status, "html": html, "facts": facts,
            "x_robots_tag": response.headers.get("x-robots-tag")}


def classify(status: int, headers: dict, title: str | None) -> str:
    """"challenge", "blocked", "error" or "ok" for one answer."""
    challenged = headers.get("cf-mitigated", "").lower() == "challenge"
    if challenged or (title and _CHALLENGE_TITLE.search(title)):
        return "challenge"
    if status in _BLOCK_STATUS:
        return "blocked"
    return "ok" if status == 200 else "error"


def _main_text(got: dict) -> dict:
    facts = got.get("facts")
    if not facts:
        return {"main_text": None, "words": None}
    return {"main_text": facts.has_main_text, "words": facts.word_count,
            "title": facts.title, "h1": bool(facts.h1), "canonical": facts.canonical,
            "jsonld_types": sorted(facts.jsonld_types), "links": len(facts.links)}


def snippet_controls(got: dict) -> list[str]:
    """Directives that limit what generative-AI search features may show of a page."""
    facts = got.get("facts")
    if not facts:
        return []
    values = [facts.robots_meta or "", got.get("x_robots_tag") or "", *facts.agent_meta.values()]
    found = []
    for value in values:
        found += [m.group(0).lower().replace(" ", "") for m in re.finditer(
            r"\b(nosnippet|noindex|max-snippet\s*:\s*-?\d+)\b", value, re.I)]
    elements = read_html(got["html"]).nosnippet_elements
    if elements:
        found.append(f"data-nosnippet on {elements} element(s)")
    return list(dict.fromkeys(found))


def _robots_decision(rules, view, url: str, token: str) -> bool:
    parts = urlsplit(view.to_public(url))
    return rules.is_allowed(token, (parts.path or "/") + (f"?{parts.query}" if parts.query else ""))


def _policy_findings(rules, state: str, crawlers: list[dict], where: str,
                     training_choice: str | None = None) -> list[dict]:
    out = []
    if state == "unreadable":
        return [finding("access.robots_unreadable", "fail", "robots.txt cannot be read", where,
                        state="not_read")]
    for name in rules.groups:
        lost = rules.lost_rules(name)
        if lost:
            out.append(finding("access.lost_rules", "warn", f"the group for {name} leaves open what "
                               f"the general group disallows: {', '.join(lost)}", where,
                               catalog_id="CRW-03"))
    training = [c["token"] for c in crawlers if c["class"] == "training"]
    if training and not any(robots_module.agent_token(t) in rules.groups for t in training):
        out.append(finding("access.no_training_decision", "warn", "no training crawler is named in "
                           "robots.txt: " + (f"the owner chose {training_choice}, and the file does "
                           "not show it" if training_choice else "the owner has not chosen for this "
                           "class"), where,
                           catalog_id="GEO-05"))
    return out


def _answer_finding(row: dict, baseline: str) -> dict | None:
    if row["answer"] in ("ok", None):
        return None
    where = f"{row['url']} as {row['agent']} (status {row['status']})"
    if row["answer"] == "not_read":
        return finding("access.not_read", "warn", f"not read: {row['reason']}", where,
                       state="not_read", family=row["family"])
    if baseline != "ok":
        return None  # the page itself fails; reported once by the baseline
    level = {"search": "fail", "user_triggered": "warn", "training": "info",
             "seo_tool": "info"}[row["class"]]
    catalog = {"search": "CRW-01", "seo_tool": None}.get(row["class"], "GEO-05")
    return finding(f"access.{row['answer']}", level, f"{row['agent']} gets {row['answer']} where "
                   "the baseline request gets the page", where, catalog_id=catalog,
                   family=row["family"])


def run(view, pairs: list[tuple[str, str | None]], crawlers: list[dict],
        training_choice: str | None = None) -> dict:
    """Fetch every pair as every agent. Returns rows, per-class counts and findings."""
    rules, robots_state = read_robots(view)
    robots_url = view.public_origin + "/robots.txt"
    findings = _policy_findings(rules, robots_state, crawlers, robots_url, training_choice)
    pages, rows = [], []
    for url, family in pairs:
        base = _fetch(url, view, BASELINE_AGENT)
        controls = snippet_controls(base)
        text = _main_text(base)
        pages.append({"url": url, "family": family, "status": base["status"],
                      "answer": base["answer"], "snippet_controls": controls, **text})
        if base["answer"] != "ok":
            findings.append(finding("access.baseline", "fail", f"the page itself answers "
                                    f"{base['answer']}", f"{url} (status {base['status']})",
                                    state="not_read" if base["answer"] == "not_read"
                                    else "measured", family=family))
        elif not text["main_text"]:
            findings.append(finding("access.no_main_text", "warn", "no main text in the raw HTML: "
                                    "a fetcher that runs no script reads an empty page", url,
                                    catalog_id="CRW-06", family=family))
        limiting = [c for c in controls if c in ("nosnippet", "noindex", "max-snippet:0")]
        if limiting:
            findings.append(finding("access.snippet_control", "warn", "the page limits what AI "
                                    f"search features may show: {', '.join(limiting)}", url,
                                    family=family))
        for crawler in crawlers:
            token = crawler["token"]
            row = {"agent": token, "class": crawler["class"], "url": url, "family": family,
                   "robots_allowed": None if robots_state == "unreadable"
                   else _robots_decision(rules, view, url, token)}
            if token.lower() in CONTROL_TOKENS:
                rows.append({**row, "answer": None, "status": None,
                             "reason": "control token: no crawler sends it"})
                continue
            got = _fetch(url, view, agent_string(token))
            row.update(answer=got["answer"], status=got["status"], reason=got["reason"],
                       **_main_text(got))
            rows.append(row)
            found = _answer_finding(row, base["answer"])
            if found:
                findings.append(found)
            elif (got["answer"] == "ok" and base["answer"] == "ok"
                  and (row["words"] or 0) * 2 < (text["words"] or 0)):
                findings.append(finding("access.different_view", "warn", f"{token} gets less than "
                                        "half the words of the baseline request", f"{url} as {token}",
                                        catalog_id="CRW-04", family=family))
    for crawler in crawlers:
        blocked = [r["url"] for r in rows
                   if r["agent"] == crawler["token"] and r["robots_allowed"] is False]
        if blocked and crawler["class"] == "search":
            findings.append(finding("access.robots_blocks_search", "fail", f"robots.txt blocks "
                                    f"search crawler {crawler['token']} from {len(blocked)} sampled "
                                    "URL(s)", f"{robots_url}: {blocked[0]}", catalog_id="GEO-05"))
    return {"pages": pages, "rows": rows, "classes": _counts(rows), "findings": findings,
            "robots": robots_state}


def _counts(rows: list[dict]) -> dict:
    out = {}
    for name in (*CLASSES, "seo_tool"):
        chosen = [r for r in rows if r["class"] == name]
        fetched = [r for r in chosen if r["answer"] is not None]
        out[name] = {
            "agents": len({r["agent"] for r in chosen}), "requests": len(fetched),
            "answers": {a: sum(r["answer"] == a for r in fetched)
                        for a in ("ok", "blocked", "challenge", "error", "not_read")},
            "without_main_text": sum(r.get("main_text") is False for r in fetched),
            "robots_blocked": sum(r["robots_allowed"] is False for r in chosen),
        }
    return out


def llms_txt(view) -> dict:
    """Presence of /llms.txt, as a fact. It is never graded."""
    url = view.public_origin + "/llms.txt"
    try:
        response, _ = live.get(url, view)
    except (FetchRefused, FetchError) as exc:
        return {"state": "not_read", "reason": str(exc), "present": None, "evidence": url}
    if response.status in (200, 404, 410):
        return {"state": "measured", "present": response.status == 200, "evidence": url}
    return {"state": "not_read", "reason": f"HTTP {response.status}", "present": None,
            "evidence": url}
