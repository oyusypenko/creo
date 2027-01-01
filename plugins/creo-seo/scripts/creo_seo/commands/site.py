"""Command group ``site``: the engine's own reading of a site over HTTP."""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit, urljoin

from ..resolver import Resolved, resolve

GENERAL_AGENTS = ("*", "Googlebot", "Bingbot")
_SITEMAP_BYTES = 50 * 1024 * 1024


def _date(text: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise argparse.ArgumentTypeError("expected YYYY-MM-DD") from None


def _positive(text: str) -> int:
    value = int(text)
    if value < 0:
        raise argparse.ArgumentTypeError("expected a number of 0 or more")
    return value


def register(subparsers) -> None:
    group = subparsers.add_parser("site", help="read the site: robots, sitemaps, pages, deploy check")
    commands = group.add_subparsers(dest="site_command", required=True)

    def add(name: str, func, text: str):
        command = commands.add_parser(name, help=text)
        command.set_defaults(func=func)
        return command

    command = add("robots", run_robots, "robots.txt by user-agent group")
    command.add_argument("--url", help="robots.txt or site address (default: site.url)")
    command.add_argument("--agent", action="append", default=[], metavar="NAME")
    _save_options(command)
    command = add("sitemaps", run_sitemaps, "read the sitemap index and its children")
    command.add_argument("--url", help="sitemap or site address (default: from robots.txt)")
    command.add_argument("--max-urls", type=_positive, default=500_000)
    _save_options(command)
    command = add("page", run_page, "facts and indexability of single pages")
    command.add_argument("urls", nargs="+", metavar="URL")
    command.add_argument("--as", dest="agent", metavar="AGENT")
    command.add_argument("--base", metavar="URL", help="fetch contract hosts from here")
    command = add("verify", run_verify, "deploy check: robots, sitemaps, sample pages")
    command.add_argument("--base", metavar="URL", help="for example repo.commands.local_url")
    command.add_argument("--sample", type=_positive, default=3, help="URLs per family (default 3)")
    command.add_argument("--max-urls", type=_positive, default=500_000)
    _save_options(command)
    command = add("crawl", run_crawl, "bounded same-site crawl")
    command.add_argument("--base", metavar="URL")
    command.add_argument("--max-pages", type=_positive, default=200)
    command.add_argument("--max-depth", type=_positive, default=5)
    command.add_argument("--no-sitemaps", action="store_true", help="do not seed from sitemaps")
    command.add_argument("--ignore-robots", action="store_true",
                         help="only against repo.commands.local_url")
    command.add_argument("--save", action="store_true",
                         help="store checks/crawl.json in the run folder")
    command.add_argument("--today", type=_date, help="run folder of --save (default: UTC today)")
    command = add("freshness", run_freshness, "stale years in content files")
    command.add_argument("globs", nargs="+", metavar="GLOB", help="relative to the project root")
    command.add_argument("--today", type=_date)
    command.add_argument("--max-age-days", type=_positive, default=90)
    command.add_argument("--date-field", default="dateModified")
    command.add_argument("--allow", action="append", default=[], metavar="PATH")
    command = add("structured-data", run_structured_data, "JSON-LD of the served HTML")
    command.add_argument("urls", nargs="+", metavar="URL")
    command.add_argument("--base", metavar="URL")


def _save_options(command) -> None:
    command.add_argument("--save", action="store_true",
                         help="store checks/site-<command>.json in the run folder")
    command.add_argument("--today", type=_date, help="date of the run (default: UTC today)")


# -- shared -----------------------------------------------------------------

def _resolve(args) -> Resolved:
    return resolve(args.contract, Path(args.cwd) if args.cwd else None)


def _view(contract, base: str | None):
    from ..contract import ContractError
    from ..fetch import FetchRefused
    from ..live import View
    from ..minischema import Problem

    try:
        return View(contract, base)
    except FetchRefused as exc:  # the declared no-fetch list cannot be read
        raise ContractError([Problem("policy.no_fetch_file", str(exc))], contract.path) from None


def _finding(level: str, check: str | None, message: str, url: str | None = None) -> dict:
    return {"level": level, "id": check, "url": url, "message": message}


def _split_disabled(contract, findings: list[dict]) -> tuple[list[dict], list[dict]]:
    """A check the contract disables is listed with its reason and never fails."""
    kept, off = [], []
    for finding in findings:
        reason = contract.disabled_checks.get(finding.get("id"))
        if reason:
            off.append({**finding, "disabled_reason": reason})
        else:
            kept.append(finding)
    return kept, off


def _emit(args, contract, command: str, data: dict, findings: list[dict], lines: list[str]) -> int:
    """Print the result and return 1 when any finding has level "fail"."""
    findings, disabled = _split_disabled(contract, findings)
    if getattr(args, "save", False):
        _save_findings(contract, _today(args).isoformat(), command, findings)
    failed = any(f["level"] == "fail" for f in findings)
    if args.json:
        print(json.dumps({"command": f"site {command}", "ok": not failed, **data,
                          "findings": findings, "disabled": disabled}, indent=2))
    else:
        for line in lines:
            print(line)
        for f in findings:
            where = f" {f['url']}" if f.get("url") else ""
            print(f"[{f['level']}] {f['id'] or '-'}{where}: {f['message']}")
        print("FAILED" if failed else "ok")
    return 1 if failed else 0


def _save_findings(contract, run_date: str, command: str, findings: list[dict]) -> None:
    """``checks/site-<command>.json``, in the shape the baseline and the board read."""
    from .. import runstore
    from ..checks import finding

    name = f"site-{command}"
    rows = [finding(name, f["level"], f["message"], url=f.get("url"), catalog=f.get("id"),
                    state=f.get("state", "measured"), evidence=f.get("url") or "site check")
            for f in findings]
    runstore.save_json(contract, run_date, f"checks/{name}.json", {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "findings": rows})


def _not_read(message: str, url: str) -> dict:
    """A request that got no answer: it fails the command and is no site finding."""
    return {**_finding("fail", None, message, url), "state": "not_read"}


# -- robots -----------------------------------------------------------------

def _closed_expected(contract) -> bool:
    return contract.stage == "prelaunch" and contract.has_module("prelaunch")


def _family_path(family) -> str | None:
    """A sample path that matches the family pattern, when one can be derived."""
    if not family.pattern:
        return None
    text = family.pattern.lstrip("^").rstrip("$")
    count = 1
    while count:  # innermost groups first: drop optional ones, else take the first branch
        text, count = re.subn(r"\((?:\?:)?([^()]*)\)([?*+]?)",
                              lambda m: "" if m[2] in ("?", "*") else m[1].split("|")[0], text)
    text = re.sub(r"(\[[^\]]*\]|\.|\\[dwS])(\{[^}]*\}|[+*?])?", "sample", text).replace("\\", "")
    return text if re.search(family.pattern, text) else None


def _robots_url(view, url: str | None) -> str:
    if not url:
        return view.public_origin + "/robots.txt"
    parts = urlsplit(url)
    if parts.path.endswith(".txt"):
        return url
    return f"{parts.scheme}://{parts.netloc}/robots.txt"


def _robots_findings(contract, parsed, url: str, lost_level: str,
                     closed_otherwise: bool = False, no_pages: str | None = None) -> list[dict]:
    """``closed_otherwise``: the shared rule (checks.stage.closed_by) already found
    the site closed, so an open robots.txt is no finding. ``no_pages``: why this host has
    nothing for crawlers, so a closed robots.txt is none either."""
    out = []
    host = urlsplit(url).hostname
    closed = _closed_expected(contract)
    for agent in () if closed and closed_otherwise else GENERAL_AGENTS:
        allowed = parsed.is_allowed(agent, "/")
        if closed and allowed:
            out.append(_finding("fail", "LCH-01", f"prelaunch site is open to {agent}", url))
        elif not closed and not allowed and not no_pages and contract.stage != "prelaunch":
            out.append(_finding("fail", None, f"{agent} is blocked from the root of {host}", url))
    for agent in parsed.groups:
        lost = parsed.lost_rules(agent)
        if lost:
            out.append(_finding(lost_level, "CRW-03", f"the group for {agent} leaves open what the "
                                f"general group disallows: {', '.join(lost)}", url))
    return out


def run_robots(args) -> int:
    from ..fetch import FetchError, FetchRefused
    from .. import live, robots

    contract = _resolve(args).contract
    view = _view(contract, args.url)
    url = _robots_url(view, args.url)
    try:
        response, _ = live.get(url, view)
    except (FetchRefused, FetchError) as exc:
        return _emit(args, contract, "robots", {"url": url},
                     [_not_read(f"robots.txt could not be read: {exc}", url)], [])
    if response.status != 200:
        return _emit(args, contract, "robots", {"url": url, "status": response.status},
                     [_finding("fail", None, f"robots.txt answers {response.status}", url)], [])
    parsed = robots.parse(response.text())
    paths = {"/": "/"}
    paths.update({f.id: p for f in contract.families if (p := _family_path(f))})
    agents = list(dict.fromkeys([*GENERAL_AGENTS, *args.agent]))
    table = {}
    for agent in agents:
        group = parsed.group_for(agent)
        table[agent] = {
            "group": group.agent if group else None,
            "rules": [["allow" if allow else "disallow", p] for allow, p in group.rules] if group else [],
            "allowed": {path: parsed.is_allowed(agent, path) for path in paths.values()},
        }
    data = {"url": url, "status": 200,
            "groups": {name: [["allow" if a else "disallow", p] for a, p in g.rules]
                       for name, g in parsed.groups.items()},
            "agents": table, "sample_paths": paths, "sitemaps": parsed.sitemaps}
    lines = [f"robots.txt: {url}"]
    for agent, row in table.items():
        state = ", ".join(f"{p} {'allowed' if ok else 'blocked'}" for p, ok in row["allowed"].items())
        lines.append(f"  {agent} (group {row['group'] or 'none'}): {state}")
    lines += [f"sitemap: {s}" for s in parsed.sitemaps]
    why = None
    if not all(parsed.is_allowed(agent, "/") for agent in GENERAL_AGENTS):
        why = live.serves_no_pages(contract, view, urlsplit(url).hostname)
    if why:
        lines.append(f"closed to crawlers and has no pages to show them ({why}): nothing to fix")
    return _emit(args, contract, "robots", data,
                 _robots_findings(contract, parsed, url, "warn", no_pages=why), lines)


# -- sitemaps ---------------------------------------------------------------

def _fetcher(view):
    from ..fetch import FetchError, FetchRefused
    from .. import live
    from ..sitemaps import SitemapFetchError

    def fetcher(url: str) -> bytes:
        try:
            response, _ = live.get(url, view, max_bytes=_SITEMAP_BYTES)
        except (FetchRefused, FetchError) as exc:
            raise SitemapFetchError(str(exc)) from None
        if response.status != 200:
            raise SitemapFetchError(f"HTTP {response.status}", response.status)
        return response.body

    return fetcher


def _sitemap_roots(view, url: str | None) -> list[str]:
    """The URL given, else the sitemap lines of robots.txt, else /sitemap.xml."""
    from ..crawl import read_robots

    if url and urlsplit(url).path not in ("", "/"):
        return [view.to_public(url)]
    found, _ = read_robots(view)
    return [view.to_public(s) for s in found.sitemaps] or [view.public_origin + "/sitemap.xml"]


def _read_sitemaps(view, roots: list[str], max_urls: int):
    from .. import sitemaps

    total = sitemaps.SitemapResult()
    seen: set[str] = set()
    for root in roots:
        part = sitemaps.read(root, _fetcher(view), max_urls=max_urls)
        total.children += part.children
        total.duplicates += part.duplicates
        total.truncated |= part.truncated
        for entry in part.urls:
            if entry.loc in seen:
                total.duplicates.append(entry.loc)
            else:
                seen.add(entry.loc)
                total.urls.append(entry)
    return total


def _by_family(contract, view, result) -> tuple[dict[str, list[str]], list[str]]:
    families: dict[str, list[str]] = {f.id: [] for f in contract.families}
    other = []
    for entry in result.urls:
        family = contract.family_for(entry.loc)
        if family:
            families[family.id].append(entry.loc)
        else:
            other.append(entry.loc)
    return families, other


def _lastmod_findings(result, today: date) -> list[dict]:
    out = []
    per_file: dict[str, list[str | None]] = {}
    for entry in result.urls:
        per_file.setdefault(entry.sitemap, []).append(entry.lastmod)
    for name, values in per_file.items():
        if len(values) > 1 and values[0] and len(set(values)) == 1:
            out.append(_finding("warn", "IDX-10", f"all {len(values)} lastmod values are {values[0]}",
                                name))
        future = sum(1 for v in values if v and v[:10] > today.isoformat())
        if future:
            out.append(_finding("warn", "IDX-10", f"{future} lastmod values are in the future", name))
    return out


def _sitemap_findings(view, result, other: list[str], today: date) -> list[dict]:
    from ..sitemaps import PROTOCOL_URLS

    out = []
    for child in result.children:
        if child.error:
            out.append(_finding("fail", "IDX-05", f"sitemap not read: {child.error}", child.url))
        elif child.count == 0:
            out.append(_finding("fail", "IDX-05", "sitemap is empty", child.url))
        elif child.count > PROTOCOL_URLS:
            out.append(_finding("fail", "IDX-05", f"{child.count} entries, over the protocol limit",
                                child.url))
        if child.kind == "index" and child.depth > 0:
            out.append(_finding("warn", "IDX-05", "a sitemap index lists another index", child.url))
    foreign = [e.loc for e in result.urls if not view.is_site(e.loc)]
    if foreign:
        out.append(_finding("fail", None, f"{len(foreign)} URLs are on a host outside the contract",
                            foreign[0]))
    if result.duplicates:
        out.append(_finding("warn", None, f"{len(result.duplicates)} duplicate URLs",
                            result.duplicates[0]))
    if other:
        out.append(_finding("warn", None, f"{len(other)} URLs match no family pattern", other[0]))
    if result.truncated:
        out.append(_finding("warn", None, "the read stopped at a cap; counts are partial"))
    return out + _lastmod_findings(result, today)


def _floor_findings(contract, view, families: dict[str, list[str]]) -> list[dict]:
    """A family with ``min_listed`` fails when the sitemaps list fewer of its URLs."""
    out = []
    for family in contract.families:
        listed = sum(1 for u in families[family.id] if view.is_site(u))
        if family.min_listed is not None and listed < family.min_listed:
            out.append(_finding("fail", "IDX-05", f"family {family.id}: {listed} sitemap URLs, "
                                f"fewer than min_listed {family.min_listed}"))
    return out


def _today(args) -> date:
    return args.today or datetime.now(timezone.utc).date()


def run_sitemaps(args) -> int:
    contract = _resolve(args).contract
    view = _view(contract, args.url)
    result = _read_sitemaps(view, _sitemap_roots(view, args.url), args.max_urls)
    families, other = _by_family(contract, view, result)
    counts = {name: len(urls) for name, urls in families.items()}
    data = {"sitemaps": [asdict(c) for c in result.children], "urls": len(result.urls),
            "families": counts, "unmatched": other[:100], "unmatched_count": len(other),
            "duplicates": result.duplicates[:100], "duplicate_count": len(result.duplicates),
            "truncated": result.truncated}
    lines = [f"{c.url}: {c.status if c.status else 'no answer'}, {c.count} entries"
             for c in result.children]
    lines += [f"family {name}: {count}" for name, count in counts.items()]
    lines.append(f"URLs: {len(result.urls)}, matching no family: {len(other)}")
    findings = _sitemap_findings(view, result, other, _today(args))
    return _emit(args, contract, "sitemaps", data,
                 findings + _floor_findings(contract, view, families), lines)


# -- page and structured data ----------------------------------------------

def _agent_string(agent: str | None) -> str | None:
    if not agent or "/" in agent or " " in agent:
        return agent
    return f"Mozilla/5.0 (compatible; {agent}; +creo-seo check)"


def run_page(args) -> int:
    from .. import live
    from ..crawl import read_robots

    contract = _resolve(args).contract
    view = _view(contract, args.base)
    rules, robots_state = read_robots(view)
    agent = args.agent or "Googlebot"
    pages, findings, lines = [], [], []
    for url in args.urls:
        facts = live.page_facts(url, view.policy, _agent_string(args.agent), view=view)
        ok, reasons = live.indexable(facts)
        allowed = None
        if robots_state != "unreadable" and view.is_site(url):
            parts = urlsplit(view.to_fetch(url))
            allowed = rules.is_allowed(agent, parts.path + (f"?{parts.query}" if parts.query else ""))
        if allowed is False:
            ok, reasons = False, [*reasons, f"robots.txt disallows {agent}"]
            if live.noindex_sources(facts):
                findings.append(_finding("fail", "IDX-02", "disallowed and noindex: the noindex "
                                         "cannot be read", url))
        pages.append({**facts, "robots_allowed": allowed, "indexable": ok, "reasons": reasons})
        if facts["state"] == "not_read":
            findings.append(_finding("fail", None, f"not read: {facts['reason']}", url))
            continue
        lines.append(f"{url}: {facts['status']}, {'indexable' if ok else 'not indexable'}"
                     f"{' (' + '; '.join(reasons) + ')' if reasons else ''}")
        lines.append(f"  title: {facts['title']}\n  canonical: {facts['canonical']}\n"
                     f"  h1: {facts['h1']}\n  json-ld: {', '.join(facts['jsonld_types']) or 'none'}")
        findings += _markup_findings(facts, url)
        if not ok:
            findings.append(_finding("warn", None, f"not indexable: {'; '.join(reasons)}", url))
    return _emit(args, contract, "page", {"agent": args.agent, "pages": pages}, findings, lines)


def run_structured_data(args) -> int:
    """Exit 1 when a required property is missing or a page cannot be read."""
    from .. import live, structured_data

    contract = _resolve(args).contract
    view = _view(contract, args.base)
    rules = structured_data.load_rules()
    findings, pages = [], []
    for url in args.urls:
        facts = live.page_facts(url, view.policy, view=view)
        if facts["state"] == "not_read" or facts["status"] != 200:
            why = facts.get("reason") or f"status {facts['status']}"
            findings.append(_finding("fail", None, f"not read: {why}", url))
            continue
        found = structured_data.validate_facts(facts, url, rules)
        pages.append({"url": url, "types": facts["jsonld_types"], "problems": found})
        levels = {"required": "fail", "recommended": "warn", "info": "info"}
        for item in found:
            findings.append({**_finding(levels[item["level"]], None, item["message"], url),
                             "type": item["type"], "property": item["property"]})
    lines = [f"{p['url']}: {', '.join(p['types']) or 'no JSON-LD'}" for p in pages]
    return _emit(args, contract, "structured-data", {"pages": pages}, findings, lines)


# -- verify -----------------------------------------------------------------

def _sample(urls: list[str], count: int) -> list[str]:
    """``count`` URLs spread evenly over the sorted list, so runs are repeatable."""
    ordered = sorted(urls)
    if count >= len(ordered):
        return ordered
    return [ordered[i * len(ordered) // count] for i in range(count)]


def _markup_findings(facts: dict, url: str) -> list[dict]:
    """What a fetcher that does not render would miss or misread."""
    out = [_finding("warn", "CRW-06", f"the {name} is outside head", url)
           for name in facts.get("outside_head", [])]
    out += [_finding("warn", "CNT-04", f"JSON-LD does not parse: {error}", url)
            for error in facts.get("jsonld_errors", [])]
    return out


def _page_findings(view, url: str, family_id: str, closed: bool) -> tuple[dict, list[dict]]:
    """A sampled URL is 200, indexable and its own canonical (noindex is fine when closed)."""
    from .. import live

    facts = live.page_facts(url, view.policy, view=view)
    row = {"url": url, "family": family_id, "status": facts.get("status")}
    if facts["state"] == "not_read":
        return row, [_finding("fail", None, f"not read: {facts['reason']}", url)]
    _, reasons = live.indexable(facts)
    if closed:
        reasons = [r for r in reasons if not r.startswith("noindex")]
    row["reasons"] = reasons
    out = [_finding("fail", "IDX-02", f"{family_id} page in the sitemap: {reason}", url)
           for reason in reasons]
    if not reasons and not facts.get("canonical"):
        out.append(_finding("warn", "IDX-02", "no canonical link", url))
    return row, out + _markup_findings(facts, url)


def _project_lines(contract, name: str) -> list[str]:
    """Entries of an optional file beside the local rules; the engine never creates it."""
    rules = contract.role_path("local_rules")
    path = rules.parent / name if rules else None
    if path is None or not path.is_file():
        return []
    text = path.read_text(encoding="utf-8", errors="replace")
    return [line.strip() for line in text.splitlines()
            if line.strip() and not line.strip().startswith("#")]


def _canary_findings(contract, view, closed: bool) -> list[dict]:
    """``canaries.txt``: every URL or path answers 200 itself and is indexable."""
    from .. import live

    out = []
    for entry in _project_lines(contract, "canaries.txt"):
        url = urljoin(view.public_origin + "/", entry)
        facts = live.page_facts(url, view.policy, view=view)
        if facts["state"] == "not_read":
            out.append(_finding("fail", None, f"canary not read: {facts['reason']}", url))
            continue
        if facts.get("chain"):
            out.append(_finding("fail", None, "canary redirects instead of answering 200", url))
            continue
        _, reasons = live.indexable(facts)
        if closed:
            reasons = [r for r in reasons if not r.startswith("noindex")]
        out += [_finding("fail", None, f"canary: {reason}", url) for reason in reasons]
    return out


def _redirect_findings(contract, view) -> list[dict]:
    """``expected-redirects.txt``: ``from -> to [status]``, at most two hops to a 200."""
    from ..fetch import FetchError, FetchRefused
    from .. import live

    out = []
    for entry in _project_lines(contract, "expected-redirects.txt"):
        match = re.fullmatch(r"(\S+)\s*->\s*(\S+)(?:\s+(30[12378]))?", entry)
        if not match:
            out.append(_finding("fail", None, f"expected-redirects.txt: not 'from -> to "
                                f"[status]': {entry}"))
            continue
        source, target = (urljoin(view.public_origin + "/", match[n]) for n in (1, 2))
        try:
            response, chain = live.get(source, view)
        except (FetchRefused, FetchError) as exc:
            out.append(_finding("fail", None, f"redirect not read: {exc}", source))
            continue
        final = view.to_public(response.final_url)
        if not chain:
            problem = f"does not redirect (status {response.status})"
        elif live.canonical_form(final) != live.canonical_form(target):
            problem = f"redirects to {final}, expected {target}"
        elif match[3] and chain[0][1] != int(match[3]):
            problem = f"redirects with {chain[0][1]}, expected {match[3]}"
        elif response.status != 200:
            problem = f"the target answers {response.status}"
        elif len(chain) > 2:
            problem = f"takes {len(chain)} hops"
        else:
            continue
        out.append(_finding("fail", None, problem, source))
    return out


def _closed_without_robots(contract, view, pages: list[dict], home: dict) -> bool:
    """A noindex header on every response closes the site whatever robots.txt says."""
    from .. import live
    from ..checks.stage import closed_by

    if "header" not in live.noindex_sources(home):
        return False
    responses = [home] + [live.page_facts(p["url"], view.policy, view=view) for p in pages]
    return bool(closed_by(contract, responses, None, None))


def _served_sitemap_findings(view, roots: list[str]) -> list[dict]:
    """A public host serves no sitemap before launch."""
    from ..checks.stage import served_sitemap
    from .. import live

    out = []
    for url in roots:
        if view.is_site(url):
            facts = live.page_facts(url, view.policy, view=view)
            message = served_sitemap(url, facts.get("status"), facts)
            if message:
                out.append(_finding("fail", "LCH-01", message, url))
    return out


def run_verify(args) -> int:
    """The deploy check. Exit 1 on any failed finding."""
    from ..fetch import FetchError, FetchRefused
    from .. import live, robots

    contract = _resolve(args).contract
    view = _view(contract, args.base)
    findings: list[dict] = []
    robots_url = view.public_origin + "/robots.txt"
    parsed, robots_status = None, None
    closed = _closed_expected(contract)
    if closed:
        from ..checks.stage import AUTH
        home = live.page_facts(view.public_origin + "/", view.policy, view=view)
        if home.get("status") in AUTH:
            findings.append(_finding("info", "LCH-01", "closed by authentication: sitemaps and "
                                     "pages were not checked", view.public_origin + "/"))
            data = {"base": view.base or view.public_origin, "sitemaps": [], "urls": 0,
                    "pages": []}
            return _emit(args, contract, "verify", data, findings,
                         [f"checked {data['base']}: closed by authentication"])
    try:
        response, _ = live.get(robots_url, view)
        robots_status = response.status
        if response.status == 200:
            parsed = robots.parse(response.text())
        else:
            findings.append(_finding("fail", None, f"robots.txt answers {response.status}", robots_url))
    except (FetchRefused, FetchError) as exc:
        findings.append(_not_read(f"robots.txt could not be read: {exc}", robots_url))
    roots = [view.public_origin + "/sitemap.xml"]
    if parsed:
        if parsed.sitemaps:
            roots = [view.to_public(s) for s in parsed.sitemaps]
        elif not closed:
            findings.append(_finding("warn", None, "robots.txt has no sitemap line", robots_url))
    result = _read_sitemaps(view, roots, args.max_urls)
    families, other = _by_family(contract, view, result)
    findings += _sitemap_findings(view, result, other, _today(args))
    findings += _floor_findings(contract, view, families)
    pages = []
    for family in contract.families:
        urls = [u for u in families[family.id] if view.is_site(u)]
        count = max(args.sample, 1) if family.conversion_page else args.sample
        if not urls:
            level = "fail" if family.conversion_page else "warn"
            findings.append(_finding(level, "IDX-04", f"no sitemap URL for family {family.id}"))
        for url in _sample(urls, count):
            row, found = _page_findings(view, url, family.id, closed)
            pages.append({**row, "conversion_page": family.conversion_page})
            findings += found
    if not contract.families:
        for url in _sample([e.loc for e in result.urls if view.is_site(e.loc)], args.sample):
            row, found = _page_findings(view, url, "-", closed)
            pages.append(row)
            findings += found
    if parsed:
        closed_otherwise = closed and _closed_without_robots(contract, view, pages, home)
        findings += _robots_findings(contract, parsed, robots_url, "fail", closed_otherwise)
    if closed and not view.local:
        findings += _served_sitemap_findings(view, roots)
    findings += _canary_findings(contract, view, closed)
    findings += _redirect_findings(contract, view)
    data = {"base": view.base or view.public_origin,
            "sitemaps": [asdict(c) for c in result.children], "urls": len(result.urls),
            "pages": pages}
    lines = [f"checked {data['base']}: {len(result.children)} sitemap files, "
             f"{len(result.urls)} URLs, {len(pages)} pages"]
    return _emit(args, contract, "verify", data, findings, lines)


# -- crawl and freshness ----------------------------------------------------

def run_crawl(args) -> int:
    """Exit 1 when a broken link or page was found."""
    from ..crawl import crawl

    contract = _resolve(args).contract
    view = _view(contract, args.base)
    if args.ignore_robots and not view.local:
        print("creo_seo: --ignore-robots is only allowed with --base set to "
              "repo.commands.local_url", file=sys.stderr)
        return 2
    seeds: tuple[str, ...] = ()
    if not args.no_sitemaps:
        found = _read_sitemaps(view, _sitemap_roots(view, None), 500_000)
        seeds = tuple(e.loc for e in found.urls)
    result = crawl(view, max_pages=args.max_pages, max_depth=args.max_depth, seeds=seeds,
                   ignore_robots=args.ignore_robots)
    findings = []
    for item in result.broken:
        why = item["status"] or item["reason"]
        findings.append(_finding("fail", None, f"broken ({why}), linked from "
                                 f"{len(item['from'])} pages", item["url"]))
    findings += [_finding("warn", None, f"redirects to {r['final_url']}", r["url"])
                 for r in result.redirects]
    if not result.pages:
        findings.append(_finding("fail", None, f"nothing was crawled (robots.txt: {result.robots})"))
    if result.truncated:
        findings.append(_finding("warn", None, "a cap stopped the crawl: pages without inbound "
                                               "links are not reliable"))
    findings += [_finding("warn", "IDX-04", "no inbound link among crawled pages", u)
                 for u in result.no_inbound[:100]]
    lines = [f"crawled {len(result.pages)} pages, {len(result.broken)} broken, "
             f"{len(result.redirects)} redirected, {len(result.no_inbound)} without inbound link, "
             f"{len(result.skipped_robots)} skipped by robots.txt"]
    if args.save:
        _save_crawl(contract, _today(args).isoformat(), result, findings)
    return _emit(args, contract, "crawl", result.as_dict(), findings, lines)


def _save_crawl(contract, run_date: str, result, findings: list[dict]) -> None:
    """The crawl for later checks: the link graph, and findings in the board's shape."""
    from .. import runstore

    kept, _ = _split_disabled(contract, findings)
    runstore.save_json(contract, run_date, "checks/crawl.json", {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "findings": [{"id": "crawl", "catalog_id": f["id"], "level": f["level"], "family": None,
                      "state": "measured", "evidence": f["url"] or "site crawl",
                      "message": f["message"]} for f in kept],
        "links": result.links, "truncated": result.truncated})


def run_freshness(args) -> int:
    """Exit 1 on stale years, 2 when the globs match no file."""
    from .. import freshness

    contract = _resolve(args).contract
    try:
        findings, files = freshness.check(
            contract.root, args.globs, today=_today(args), max_age_days=args.max_age_days,
            date_field=args.date_field, allow=tuple(args.allow))
    except ValueError as exc:
        print(f"creo_seo: {exc}", file=sys.stderr)
        return 2
    if not files:
        print("creo_seo: no content file matches the patterns", file=sys.stderr)
        return 2
    rows = [{**_finding("fail", "CNT-06", f"{f.reason}: {f.text}", f"{f.file}:{f.line}"),
             "file": f.file, "line": f.line, "year": f.year, "where": f.where} for f in findings]
    return _emit(args, contract, "freshness", {"files": len(files)}, rows,
                 [f"read {len(files)} files"])
