"""What the edge in front of the site is set to do, from the stored reading.

The reading ``readings/edge_config.json`` of the run is the only source: the
engine has no client for any edge and never writes its configuration. No
reading, or a part missing from it, is reported as ``not_read``, never passed.
Bot rules are read in the order the record lists them; a site-wide allow ends
the evaluation for the crawlers it names.
"""

from __future__ import annotations

import re
from urllib.parse import urlsplit

from .. import live, robots as robots_module, runstore
from ..collectors.edge_config import CAPABILITY, missing_sections
from ..commands import site as site_cmd
from ..fetch import FetchError, FetchRefused
from . import Context, check, finding
from .robots_policy import CLASSES, _rules, choices, matrix

NAME = "edge"
DAY = 86400
# Crawlers of classic search engines: an edge's "AI bots" group does not mean them.
CLASSIC_SEARCH = frozenset(("googlebot", "bingbot", "applebot", "duckduckbot"))
STOPPING = ("block", "challenge")
_ALL = ("", "/", "*", "/*", "**", "/**")


def _row(level: str, message: str, evidence: str, **more) -> dict:
    row = finding(NAME, level, message, evidence=f"edge configuration, {evidence}", **more)
    row["kind"] = "edge"
    return row


# -- paths -------------------------------------------------------------------

def _literal_prefix(pattern: str) -> str | None:
    """The fixed start of an anchored family pattern."""
    if not pattern.startswith("^"):
        return None
    found = re.match(r"(?:\\[^A-Za-z0-9]|[^.*+?()\[\]{}|\\^$])*", pattern[1:])
    return re.sub(r"\\(.)", r"\1", found[0]) or None


def _own_path(contract, text: str) -> str | None:
    """The path of a rule's pattern on the main host; None for another host."""
    text = text.strip()
    if "://" not in text and not text.startswith(("/", "*")) and "." in text.split("/")[0]:
        text = "https://" + text
    if "://" not in text:
        return text if text.startswith(("/", "*")) or not text else "/" + text
    parts = urlsplit(text)
    main = urlsplit(contract.url).hostname
    return (parts.path or "/") if (parts.hostname or "*") in (main, "*") else None


def _families_of(contract, path: str) -> list[str]:
    """Families with a page under the pattern; without "*" it is a prefix."""
    prefix = path.split("*")[0]
    sample = path.replace("*", "x")
    sample = sample if sample.startswith("/") else "/" + sample
    stem = sample.rstrip("/")
    samples = (sample, stem + "/", stem + "/x", stem + "/x/")
    out = []
    for family in contract.families:
        if not family.pattern:
            continue
        start = _literal_prefix(family.pattern)
        broad = bool(start) and len(prefix) > 1 and start.startswith(prefix)
        if broad or any(re.search(family.pattern, s) for s in samples):
            out.append(family.id)
    return out


def scope(contract, paths: list[str] | None) -> tuple[bool, list[str]]:
    """(covers the whole site, families covered); no paths means the whole site."""
    own = [_own_path(contract, p) for p in paths or [""]]
    if any(p in _ALL for p in own):
        return True, [f.id for f in contract.families]
    found = [f for p in own if p is not None for f in _families_of(contract, p)]
    return False, list(dict.fromkeys(found))


# -- crawlers ----------------------------------------------------------------

def _named(targets, crawler: dict) -> bool:
    names = {t.lower() for t in ([targets] if isinstance(targets, str) else targets)}
    token = crawler["token"].lower()
    return (token in names or bool(names & {"all_bots", "verified_bots"})
            or ("ai_bots" in names and token not in CLASSIC_SEARCH))


def _bot_rule_hits(contract, record: dict) -> list[tuple[str, str, dict, bool]]:
    """(evidence, action, crawler, reaches public pages) per blocked crawler."""
    out = []
    for crawler in matrix():
        for rule in record.get("bot_rules") or []:
            if not rule.get("enabled", True) or not _named(rule["targets"], crawler):
                continue
            whole, families = scope(contract, rule.get("paths"))
            if rule["action"] == "allow" and whole:
                break
            if rule["action"] not in STOPPING:
                continue
            public = whole or bool(families) or not contract.families
            out.append((f"bot rule {rule['name']!r}", rule["action"], crawler, public))
            if whole:
                break
    return out


def _setting_hits(record: dict) -> list[tuple[str, str, dict, bool]]:
    setting = record.get("ai_crawlers") or {}
    each = {k.lower(): v for k, v in (setting.get("per_crawler") or {}).items()}
    out = []
    for crawler in matrix():
        token = crawler["token"].lower()
        action = each.get(token)
        if action is None and setting.get("setting") == "block" and token not in CLASSIC_SEARCH:
            action = "block"
        if action in STOPPING:
            out.append(("AI crawler setting", action, crawler, True))
    return out


def crawler_findings(context: Context, record: dict) -> list[dict]:
    """Rules 1 and 2: the edge against the owner's choice per crawler class."""
    contract, chosen = context.contract, choices(context.contract)
    hits = _bot_rule_hits(contract, record) + _setting_hits(record)
    groups: dict[tuple, list[str]] = {}
    for evidence, action, crawler, public in hits:
        groups.setdefault((evidence, action, crawler["class"], public), []).append(crawler["token"])
    out = []
    for (evidence, action, name, public), tokens in groups.items():
        unwanted = name == "search" or chosen.get(name) == "allow"
        who = f"{', '.join(tokens)} ({name})"
        catalog = "CRW-01" if name == "search" else "EDG-01"
        if not unwanted:
            if chosen.get(name) is None:
                out.append(_row("info", f"the edge answers {action} to {who}; the owner has not "
                                f"chosen for {name} crawlers", evidence))
            continue
        why = "they are search crawlers" if name == "search" else f"the owner allows {name}"
        if not public:
            out.append(_row("info", f"the edge answers {action} to {who} on paths that match no "
                            "declared page family", evidence))
        elif contract.stage == "prelaunch":
            out.append(_row("info", f"the edge answers {action} to {who}; the site is not "
                            "launched, lift this at launch", evidence))
        else:
            out.append(_row("fail", f"the edge answers {action} to {who}, and {why}",
                            evidence, catalog=catalog))
    if "bot_rules" in record or "ai_crawlers" in record:
        stopped = {c["token"] for _, _, c, public in hits if public}
        for name in CLASSES:
            if chosen.get(name) != "block":
                continue
            open_ones = [c["token"] for c in matrix()
                         if c["class"] == name and c["token"] not in stopped]
            if open_ones:
                out.append(_row("info", f"the owner blocks {name} crawlers and the edge lets "
                                f"through: {', '.join(open_ones)}; robots.txt may be where the "
                                "choice is enforced", f"{name} crawlers"))
    if (record.get("ai_crawlers") or {}).get("setting") == "unknown":
        out.append(_row("info", "the AI crawler setting could not be told", "AI crawler setting",
                        state="not_read"))
    return out


# -- robots, challenges, redirects, cache ------------------------------------

def _repository_robots(context: Context) -> tuple[robots_module.Robots | None, str]:
    local_url = context.contract.repo.get("commands", {}).get("local_url")
    if not local_url:
        return None, "repo.commands.local_url is not set"
    url = context.view.public_origin + "/robots.txt"
    try:
        response, _ = live.get(url, live.View(context.contract, local_url))
    except (FetchRefused, FetchError):
        return None, "the local build does not answer"
    if response.status != 200:
        return None, f"the local build answers {response.status}"
    return robots_module.parse(response.text()), ""


def managed_robots_findings(context: Context, record: dict) -> list[dict]:
    """Rule 3: a managed robots.txt must say what the repository says."""
    managed = record.get("managed_robots")
    if managed is None:
        return []
    where = "managed robots.txt"

    def unread(why: str) -> list[dict]:
        return [_row("info", why, where, catalog="CRW-02", state="not_read")]

    if managed.get("enabled") is None:
        return unread("whether the edge manages robots.txt could not be told")
    if not managed["enabled"]:
        return []
    if managed.get("text") is None:
        return unread("the edge manages robots.txt; its text was not read")
    wanted, why = _repository_robots(context)
    if wanted is None:
        return unread(f"the edge manages robots.txt; it was not compared: {why}")
    served = robots_module.parse(managed["text"])
    mine, theirs = _rules(wanted), _rules(served)
    added = sorted(a for a, rules in theirs.items() if rules - mine.get(a, set()))
    differs = sorted(a for a in mine.keys() | theirs.keys() if mine.get(a) != theirs.get(a))
    if not differs and set(wanted.sitemaps) == set(served.sitemaps):
        return []
    parts = []
    if added:
        parts.append(f"rules the project did not write for: {', '.join(added)}")
    if differs:
        parts.append(f"groups that differ: {', '.join(differs)}")
    else:
        parts.append("sitemap lines differ")
    return [_row("warn", "the managed robots.txt is not the repository's; " + "; ".join(parts),
                 where, catalog="CRW-02")]


def challenge_findings(context: Context, record: dict) -> list[dict]:
    """Rule 4: no challenge in front of a public page family."""
    contract = context.contract
    level = "info" if contract.stage == "prelaunch" else "fail"
    catalog = None if level == "info" else "EDG-02"
    out = []
    for item in record.get("challenges") or []:
        paths = item.get("paths")
        kind = item.get("kind") or "unnamed"
        where = f"challenge ({kind}) on {', '.join(paths) if paths else 'every path'}"
        whole, families = scope(contract, paths)
        if whole:
            out.append(_row(level, f"a {kind} challenge covers the whole site", where,
                            catalog=catalog))
        elif families:
            out += [_row(level, f"a {kind} challenge covers pages of the family {name}", where,
                         catalog=catalog, family=name) for name in families]
        else:
            out.append(_row("info", f"a {kind} challenge covers paths of no declared page family",
                            where))
    return out


def _address(origin: str, text: str) -> tuple[str, str, str]:
    """(scheme, host, path) of a redirect side; a bare path is on the site."""
    text = text.strip()
    if "://" not in text:
        first = text.split("/")[0]
        if text.startswith(("/", "*", "$")):
            text = origin + "/" + text.lstrip("/")
        elif "." in first:
            text = "https://" + text
        else:
            text = origin + "/" + text
    parts = urlsplit(text)
    return parts.scheme, (parts.netloc or "").lower(), parts.path or "/"


def _expected_redirects(context: Context) -> set[tuple]:
    out = set()
    for line in site_cmd._project_lines(context.contract, "expected-redirects.txt"):
        found = re.fullmatch(r"(\S+)\s*->\s*(\S+)(?:\s+30[12378])?", line)
        if found:
            origin = context.view.public_origin
            out.add((_address(origin, found[1])[1:], _address(origin, found[2])[1:]))
    return out


def redirect_findings(context: Context, record: dict) -> list[dict]:
    """Rule 5: the canonical host and family URLs stay where the contract says."""
    contract = context.contract
    origin = context.view.public_origin
    main = urlsplit(origin)
    expected = _expected_redirects(context)
    hosts = [h.lower() for h in contract.hosts]
    out = []
    for rule in record.get("redirect_rules") or []:
        scheme, host, path = _address(origin, rule["from"])
        to_scheme, to_host, to_path = _address(origin, rule["to"])
        if ((host, path), (to_host, to_path)) in expected:
            continue
        canonical = host in (main.netloc, "*")
        contract_host = canonical or host in hosts
        wildcard = "*" in path
        families = (scope(contract, [path])[1] if wildcard else
                    [f.id for f in [contract.family_for(path)] if f]) if contract_host else []
        if (to_scheme, to_host) == (main.scheme, main.netloc):
            # http to https, or another host moved onto the canonical one.
            same_path = to_path.split("$")[0].rstrip("*") == path.rstrip("*")
            if (not canonical and not families) or (scheme != to_scheme and same_path):
                continue
        leaves = canonical and to_host not in hosts
        if not (families or leaves or (canonical and path in _ALL)):
            continue
        status = rule.get("status") or "unknown status"
        out.append(_row("warn", f"the edge redirects {rule['from']} to {rule['to']} ({status}), "
                        "which the contract does not expect", f"redirect of {rule['from']}",
                        catalog="EDG-03", family=families[0] if len(families) == 1 else None))
    return out


def other_findings(record: dict) -> list[dict]:
    """Rules 6 and 7: long HTML caching and edge rewriting of HTML."""
    out = []
    for rule in record.get("cache_rules") or []:
        ttl = rule.get("html_ttl_seconds")
        if ttl and ttl > DAY and not rule.get("bypass_on_cookie"):
            paths = ", ".join(rule.get("paths") or []) or "every path"
            out.append(_row("info", f"HTML is cached for {ttl} seconds, with no bypass on a "
                            "cookie recorded", f"cache rule for {paths}"))
    changes = record.get("html_changes")
    if changes:
        out.append(_row("info", f"the edge rewrites HTML ({', '.join(changes)}): compare raw and "
                        "rendered output", "HTML rewriting"))
    return out


def _reading(context: Context) -> tuple[dict | None, str]:
    try:
        env = runstore.load_reading(context.contract, context.today.isoformat(), CAPABILITY)
    except runstore.RunStoreError as exc:
        return None, str(exc)
    if env is None:
        declared = context.contract.source(CAPABILITY)
        if not declared or declared.get("access") == "none":
            return None, "sources.edge_config is not declared"
        return None, f"no edge_config reading in the run of {context.today.isoformat()}"
    if env.get("status") == "unavailable" or not env.get("rows"):
        return None, env.get("reason") or "the reading is empty"
    return env["rows"][0], ""


@check(NAME, "CRW-01", "CRW-02", "EDG-01", "EDG-02", "EDG-03", modules=("edge",),
       source=CAPABILITY)
def edge(context: Context) -> list[dict]:
    """The seven edge rules over the run's reading."""
    record, why = _reading(context)
    if record is None:
        return [_row("info", f"edge configuration was not read: {why}", "no reading",
                     state="not_read")]
    out = (crawler_findings(context, record) + managed_robots_findings(context, record)
           + challenge_findings(context, record) + redirect_findings(context, record)
           + other_findings(record))
    missing = missing_sections(record)
    if missing:
        out.append(_row("info", f"not in the reading, so not checked: {', '.join(missing)}",
                        "missing sections", state="not_read"))
    return out
