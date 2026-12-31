"""A bounded same-site crawl: breadth first, capped, polite to robots.txt."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from urllib.parse import urlsplit

from . import live, robots as robots_module
from .fetch import FetchError, FetchRefused

USER_AGENT_TOKEN = "creo-seo"


@dataclass
class CrawlResult:
    pages: dict[str, dict] = field(default_factory=dict)  # public URL -> facts, depth
    links: dict[str, list[str]] = field(default_factory=dict)  # internal link graph
    no_inbound: list[str] = field(default_factory=list)
    redirects: list[dict] = field(default_factory=list)
    broken: list[dict] = field(default_factory=list)
    skipped_robots: list[str] = field(default_factory=list)
    truncated: bool = False
    robots: str = "read"  # read | missing | unreadable | ignored

    def as_dict(self) -> dict:
        return asdict(self)


def read_robots(view: live.View) -> tuple[robots_module.Robots, str]:
    """4xx means everything is allowed; 5xx or no answer means nothing is (RFC 9309)."""
    try:
        response, _ = live.get(view.public_origin + "/robots.txt", view)
    except (FetchRefused, FetchError):
        return robots_module.disallow_all(), "unreadable"
    if response.status == 200:
        return robots_module.parse(response.text()), "read"
    if 400 <= response.status < 500:
        return robots_module.Robots(), "missing"
    return robots_module.disallow_all(), "unreadable"


def _path(url: str) -> str:
    parts = urlsplit(url)
    return (parts.path or "/") + (f"?{parts.query}" if parts.query else "")


def crawl(view: live.View, start: str | None = None, *, max_pages: int = 200, max_depth: int = 5,
          seeds: tuple[str, ...] = (), ignore_robots: bool = False,
          user_agent: str | None = None) -> CrawlResult:
    """Crawl from ``start``; ``seeds`` (sitemap URLs) are read after the linked pages.

    ``ignore_robots`` is accepted only for the local run of a site.
    """
    if ignore_robots and not view.local:
        raise ValueError("ignore_robots is only allowed against the local run of the site")
    result = CrawlResult()
    if ignore_robots:
        rules, result.robots = robots_module.Robots(), "ignored"
    else:
        rules, result.robots = read_robots(view)
    start = live.canonical_form(start or view.public_origin + "/")
    seeds = tuple(live.canonical_form(s) for s in seeds if view.is_site(s))
    queue: list[tuple[str, int]] = [(start, 0)]
    queued = {start}
    sources: dict[str, list[str]] = {}
    pending_seeds = list(seeds)
    while queue or pending_seeds:
        if not queue:
            seed = pending_seeds.pop(0)
            if seed in queued:
                continue
            queued.add(seed)
            queue.append((seed, 0))
        url, depth = queue.pop(0)
        if not rules.is_allowed(USER_AGENT_TOKEN, _path(url)):
            result.skipped_robots.append(url)
            continue
        if len(result.pages) >= max_pages:
            result.truncated = True
            break
        facts = live.page_facts(url, view.policy, user_agent, view=view)
        facts["depth"] = depth
        result.pages[url] = facts
        if facts["state"] == "not_read":
            result.broken.append({"url": url, "status": None, "reason": facts["reason"]})
            continue
        if facts["chain"]:
            result.redirects.append({"url": url, "chain": facts["chain"],
                                     "final_url": facts["final_url"], "status": facts["status"]})
        if facts["status"] >= 400:
            result.broken.append({"url": url, "status": facts["status"], "reason": "http"})
            continue
        if not view.is_site(facts["final_url"]):
            continue
        targets = []
        for link in facts["links"]:
            link = live.canonical_form(view.to_public(link))
            if view.is_site(link):
                targets.append(link)
        result.links[url] = list(dict.fromkeys(targets))
        for target in result.links[url]:
            if target != url:
                sources.setdefault(target, []).append(url)
            if target not in queued:
                if depth < max_depth:
                    queued.add(target)
                    queue.append((target, depth + 1))
                else:
                    result.truncated = True
    for item in result.broken + result.redirects:
        item["from"] = sources.get(item["url"], [])
    known = dict.fromkeys([*result.pages, *seeds] if result.pages else [])
    result.no_inbound = [u for u in known if u != start and u not in sources]
    return result
