"""Stage checks: the closed state before launch, the opening, a domain move.

Closed means: an authentication answer, or a noindex header on every response
read, or robots rules that disallow every agent. A noindex meta tag alone does
not close a site. A host that cannot be read is never reported as closed.
``closed_by`` is the one place of this rule: the audit and ``site verify`` use it.
A sitemap served by a public host before launch is a finding of its own; the
local run is not the open web, so there it is none.
"""

from __future__ import annotations

from urllib.parse import urljoin, urlsplit, urlunsplit

from .. import live, robots
from ..commands import site as site_cmd
from ..fetch import FetchError, FetchRefused
from . import Context, check, finding
from .robots_policy import matrix

AUTH = (401, 403)
PERMANENT = (301, 308)


def _paths(context: Context) -> list[str]:
    found = (site_cmd._family_path(f) for f in context.contract.families)
    return list(dict.fromkeys(["/", *filter(None, found)]))


def _open_agents(paths: list[str], rules) -> list[str]:
    tokens = [*site_cmd.GENERAL_AGENTS, *rules.groups,
              *(c["token"] for c in matrix() if c["class"] == "search")]
    return list(dict.fromkeys(
        t for t in tokens if any(rules.is_allowed(t, p) for p in paths)))


def family_paths(contract) -> list[str]:
    found = (site_cmd._family_path(f) for f in contract.families)
    return list(dict.fromkeys(["/", *filter(None, found)]))


def closed_by(contract, responses: list[dict], robots_status: int | None, rules) -> list[str]:
    """The ways a host is closed: "auth", "header", "robots". Empty means open.

    ``responses`` are the facts of the pages read, the home page first; ``rules``
    is the parsed robots.txt, None when it was not served.
    """
    read = [r for r in responses if r.get("state") != "not_read"]
    found = []
    if (read and read[0].get("status") in AUTH) or robots_status in AUTH:
        found.append("auth")
    if read and all("header" in live.noindex_sources(r) for r in read):
        found.append("header")
    if rules is not None and not _open_agents(family_paths(contract), rules):
        found.append("robots")
    return found


def served_sitemap(url: str, status: int | None, facts: dict) -> str | None:
    """The message for a sitemap a public host serves before launch, else None."""
    if status == 200 and "header" not in live.noindex_sources(facts):
        return "a sitemap is served to the open web before launch"
    return None


def closed_host(context: Context, host: str) -> list[dict]:
    """Every way ``host`` is open to the web. Empty means closed."""
    opened, sitemaps = _closed_parts(context, host)
    return opened + sitemaps


def expected_closed(context: Context) -> tuple[set[str], list[dict]]:
    """Before launch a closed host is the expected state: (closed hosts, findings).

    One info line per closed host; the failures of ``closed_host`` otherwise. A
    host in the set gets no "noindex" or "blocked" failure from other commands.
    """
    closed, out = set(), []
    for host in context.hosts():
        opened, sitemaps = _closed_parts(context, host)
        if not opened:
            closed.add(host.lower())
            out.append(finding("stage_closed", "info", f"{host}: closed (expected before launch)",
                               url=context.origin(host) + "/", catalog="LCH-01"))
        out += opened + sitemaps
    return closed, out


def _closed_parts(context: Context, host: str) -> tuple[list[dict], list[dict]]:
    """(ways the host is open, sitemaps it serves to the open web)."""
    origin = context.origin(host)
    home = context.page(origin + "/")
    status, rules, robots_url = context.robots(host)

    def fail(message, url, state="measured"):
        return finding("stage_closed", "fail", message, url=url, catalog="LCH-01", state=state)

    if not home.read:
        return [fail(f"{host} could not be verified closed: {home.facts['reason']}", home.url,
                     "not_read")], []
    out = []
    responses = [home.facts]
    if "header" in live.noindex_sources(home.facts):  # it closes only when every answer has it
        netloc = urlsplit(origin).netloc
        responses += [p.facts for p in context.sample if urlsplit(p.url).netloc == netloc]
    if not closed_by(context.contract, responses, status, rules):
        if status is None or status >= 500:
            out.append(fail(f"{host} could not be verified closed: robots.txt answers {status}",
                            robots_url, "not_read"))
        else:
            open_to = ", ".join(_open_agents(family_paths(context.contract), rules)) \
                if rules else "every agent"
            out.append(fail(f"{host} is open: no authentication, no noindex header on every "
                            f"response, robots.txt ({status}) allows {open_to}", robots_url))
    served: list[dict] = []
    if context.view.local:
        return out, served
    sitemaps = [*(rules.sitemaps if rules else []), origin + "/sitemap.xml"]
    for url in dict.fromkeys(context.view.to_public(s) for s in sitemaps):
        if not context.view.is_site(url):
            continue
        page = context.page(url)
        message = served_sitemap(url, page.status, page.facts)
        if message:
            served.append(fail(message, url))
    return out, served


def closed_state(context: Context) -> list[dict]:
    """The closed state of every host of the contract."""
    out = [f for host in context.hosts() for f in closed_host(context, host)]
    wild = [h for h in context.contract.hosts if h.startswith("*.")]
    for host in wild:
        out.append(finding("stage_closed", "warn", f"{host} names no single host; check each one",
                           catalog="LCH-01", state="not_read"))
    if context.view.local and len(context.contract.hosts) > 1:
        out.append(finding("stage_closed", "info", "a local run shows one host; the others were "
                           "not checked", url=context.view.public_origin, catalog="LCH-01",
                           state="not_read"))
    return out


@check("stage_closed", "LCH-01", stages=("prelaunch",))
def prelaunch(context: Context) -> list[dict]:
    return closed_state(context)


def _http_redirect(context: Context, host: str) -> list[dict]:
    url = f"http://{host}/"
    try:
        response = live.fetch(url, context.view.policy, follow=False)
    except (FetchRefused, FetchError) as exc:
        return [finding("stage_opening", "warn", f"the http address was not read: {exc}", url=url,
                        catalog="LCH-01", state="not_read")]
    target = response.headers.get("location", "")
    if response.status in PERMANENT and target.startswith("https://"):
        return []
    return [finding("stage_opening", "warn", f"the http address answers {response.status} instead "
                    "of one permanent redirect to https", url=url, catalog="LCH-01")]


@check("stage_opening", "LCH-01", stages=("launch",))
def opening(context: Context) -> list[dict]:
    """The opening checklist: nothing left closed on any host."""
    out = []

    def add(level, message, url, state="measured"):
        out.append(finding("stage_opening", level, message, url=url, catalog="LCH-01", state=state))

    for host in context.hosts():
        status, rules, robots_url = context.robots(host)
        if status is None or status >= 500 or status in AUTH:
            add("fail", f"robots.txt answers {status}", robots_url,
                "not_read" if status is None else "measured")
        elif rules is not None:
            searchers = ["*", *(c["token"] for c in matrix() if c["class"] == "search")]
            blocked = [a for a in searchers if not rules.is_allowed(a, "/")]
            if blocked and not context.no_pages(host):
                add("fail", f"still closed by robots.txt for {', '.join(blocked)}", robots_url)
        main = host == urlsplit(context.view.public_origin).hostname
        if main and not (rules and rules.sitemaps):
            add("warn", "robots.txt has no sitemap line", robots_url)
        home = context.page(context.origin(host) + "/")
        if not home.read:
            add("fail", f"not read: {home.facts['reason']}", home.url, "not_read")
        elif not context.no_pages(host):
            if home.status != 200:
                add("fail", f"the home address answers {home.status}", home.url)
            for source in live.noindex_sources(home.facts):
                add("fail", f"still closed by a noindex in {source}", home.url)
        if not context.view.local:
            out += _http_redirect(context, host)
    return out


# -- domain move -------------------------------------------------------------

def read_map(text: str, old: str, new: str) -> list[tuple[str, str]]:
    """Lines "old-address new-address"; paths are completed with the origins."""
    pairs = []
    for number, line in enumerate(text.splitlines(), start=1):
        parts = line.split("#", 1)[0].split()
        if not parts:
            continue
        if len(parts) != 2:
            raise ValueError(f"redirect map line {number}: expected two addresses")
        pairs.append((old + parts[0] if parts[0].startswith("/") else parts[0],
                      new + parts[1] if parts[1].startswith("/") else parts[1]))
    return pairs


def moved_pairs(context: Context, old: str) -> list[tuple[str, str]]:
    """Sampled sitemap URLs of the new site, each with its path on the old host."""
    new = urlsplit(context.view.public_origin)
    before = urlsplit(old)
    pairs = [(old + "/", context.view.public_origin + "/")]
    for page in context.sample:
        parts = urlsplit(page.url)
        if parts.netloc == new.netloc:
            pairs.append((urlunsplit((before.scheme, before.netloc, parts.path, parts.query, "")),
                          page.url))
    return list(dict.fromkeys(pairs))


def domain_move(context: Context, old: str, pairs: list[tuple[str, str]]) -> list[dict]:
    """Old addresses answer one permanent redirect to a self-canonical page, and
    the new site no longer names the old host (LCH-02)."""
    out = []
    old_host = urlsplit(old).hostname

    def add(message, url, level="fail", state="measured"):
        out.append(finding("domain_move", level, message, url=url, catalog="LCH-02",
                           family=context.family_of(url), state=state))

    def get(url):
        try:
            return live.fetch(url, context.view.policy, follow=False)
        except (FetchRefused, FetchError) as exc:
            add(f"not read: {exc}", url, "fail", "not_read")
            return None

    robots_url = old + "/robots.txt"
    response = get(robots_url)
    if response is not None and response.status == 200:
        rules = robots.parse(response.text())
        if not rules.is_allowed("Googlebot", "/") or not rules.is_allowed("Bingbot", "/"):
            add("the old host is closed to crawlers: they never see the redirects", robots_url)
    for before, after in pairs:
        response = get(before)
        if response is None:
            continue
        location = response.headers.get("location")
        if response.status not in PERMANENT or not location:
            add(f"answers {response.status}, expected one permanent redirect to {after}", before)
            continue
        target = urljoin(before, location)
        if live.canonical_form(target) != live.canonical_form(after):
            add(f"redirects to {target}, expected {after} in one hop", before)
            continue
        page = context.page(after)
        if not page.ok:
            add(f"the target does not answer 200 directly (status {page.status})", after)
        elif live.canonical_form(page.facts.get("canonical") or "") != live.canonical_form(after):
            add(f"the target names {page.facts.get('canonical')} as canonical", after)
    stale = [e.loc for e in context.sitemaps.urls if urlsplit(e.loc).hostname == old_host]
    if stale:
        add(f"{len(stale)} sitemap URLs still use the old host", stale[0])
    for page in context.sample:
        if urlsplit(page.facts.get("canonical") or "").hostname == old_host:
            add("the canonical still names the old host", page.url)
    return out
