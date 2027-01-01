"""Read pages of the live or locally running site.

A ``View`` separates two addresses of one page: the public URL (what the
contract, sitemaps and canonicals name) and the URL actually fetched. With a
base such as ``repo.commands.local_url`` every URL on a contract host is
requested from the base instead, and reported under its public name. When the
base is the local run, no public host can be requested at all, redirects
included.
"""

from __future__ import annotations

import dataclasses
from urllib.parse import urljoin, urlsplit, urlunsplit

from .fetch import FetchError, FetchPolicy, FetchRefused, fetch
from .htmlmeta import PageFacts, extract

_REDIRECTS = (301, 302, 303, 307, 308)
_PORTS = {"http": 80, "https": 443}


def canonical_form(url: str) -> str:
    """Comparable form: lower-case scheme and host, no default port, no fragment."""
    parts = urlsplit(url.strip())
    scheme = parts.scheme.lower()
    host = (parts.hostname or "").lower()
    try:
        port = parts.port
    except ValueError:
        port = None
    if port and port != _PORTS.get(scheme):
        host = f"{host}:{port}"
    return urlunsplit((scheme, host, parts.path or "/", parts.query, ""))


def _origin(url: str) -> str:
    parts = urlsplit(canonical_form(url))
    return f"{parts.scheme}://{parts.netloc}"


def _with_origin(url: str, origin: str) -> str:
    parts = urlsplit(url)
    target = urlsplit(origin)
    return urlunsplit((target.scheme, target.netloc, parts.path or "/", parts.query, ""))


class View:
    """Public names, fetch addresses and the fetch policy of one site."""

    def __init__(self, contract, base: str | None = None) -> None:
        self.contract = contract
        self.public_origin = _origin(contract.url)
        self.hosts = {h.lower() for h in contract.hosts}
        policy = FetchPolicy.from_contract(contract)
        self.base = _origin(base) if base else None
        # A base on a contract host is that host itself, not a stand-in for the site.
        if self.base and (self.base == self.public_origin
                          or urlsplit(self.base).hostname in self.hosts):
            self.base = None
        self.local = self.base is not None and policy.is_local(self.base)
        if self.local:
            policy = dataclasses.replace(policy, allowed_hosts=frozenset())
        self.policy = policy

    def is_site(self, url: str) -> bool:
        """True when the URL is on a contract host (or the base standing in for it)."""
        host = (urlsplit(url).hostname or "").lower()
        if self.base and _origin(url) == self.base:
            return True
        return host in self.hosts or any(
            h.startswith("*.") and host.endswith(h[1:]) for h in self.hosts)

    def to_fetch(self, url: str) -> str:
        url = urljoin(self.public_origin + "/", url)
        return _with_origin(url, self.base) if self.base and self.is_site(url) else url

    def to_public(self, url: str) -> str:
        if self.base and _origin(url) == self.base:
            return _with_origin(url, self.public_origin)
        return url


def get(url: str, view: View, *, user_agent: str | None = None, max_bytes: int | None = None):
    """GET under the view, following redirects by hand so each hop is mapped.

    Returns (Response, chain) where ``chain`` is [(public url, status), ...] and
    ``response.final_url`` is the fetch address. Raises FetchRefused, FetchError.
    """
    policy = view.policy
    if max_bytes:
        policy = dataclasses.replace(policy, max_bytes=max_bytes)
    current = view.to_fetch(url)
    chain: list[tuple[str, int]] = []
    while True:
        response = fetch(current, policy, user_agent=user_agent, follow=False)
        location = response.headers.get("location")
        if response.status not in _REDIRECTS or not location:
            return response, chain
        chain.append((view.to_public(current), response.status))
        if len(chain) > policy.max_redirects:
            raise FetchRefused("too_many_redirects", f"more than {policy.max_redirects} redirects")
        current = view.to_fetch(urljoin(view.to_public(current), location))


def _facts(page: PageFacts) -> dict:
    data = dataclasses.asdict(page)
    data["jsonld_types"] = sorted(page.jsonld_types)
    return data


def serves_no_pages(contract, view: View, host: str) -> str | None:
    """Why crawlers may be kept out of a second host: it has no pages for people.

    An API or a tool server answers with data, or with nothing at its root. None: the host
    serves pages, or nothing shows that it does not (a refused or failed request is no proof).
    """
    host = host.lower()
    if host == (urlsplit(view.public_origin).hostname or "").lower():
        return None
    if host in contract.closed_hosts:
        return "site.closed_hosts names it as closed on purpose"
    url = f"{urlsplit(view.public_origin).scheme}://{host}/"
    try:
        response, _ = get(url, view)
    except (FetchRefused, FetchError):
        return None
    status, kind = response.status, response.headers.get("content-type", "").split(";")[0].strip()
    if status in (403, 429) or status >= 500:
        return None
    if status in (401, 404, 405, 410):
        return f"its root address answers {status}"
    if status == 200 and kind and "html" not in kind.lower():
        return f"its root address answers with {kind}, not a page"
    return None


def page_facts(url: str, policy: FetchPolicy, user_agent: str | None = None, *,
               view: View | None = None) -> dict:
    """Status, redirects, headers and PageFacts of one URL.

    Never raises on a refusal or a failed request: then the result is
    ``{"state": "not_read", "reason": code, "url": url}``.
    """
    try:
        if view is None:
            response = fetch(url, policy, user_agent=user_agent)
            chain, final = response.chain, response.final_url
            public = url
        else:
            response, chain = get(url, view, user_agent=user_agent)
            final = view.to_public(response.final_url)
            public = view.to_public(view.to_fetch(url))
    except FetchRefused as exc:
        return {"state": "not_read", "reason": exc.code, "url": url}
    except FetchError:
        return {"state": "not_read", "reason": "network", "url": url}
    content_type = response.headers.get("content-type", "")
    is_html = not content_type or "html" in content_type.lower()
    facts = {
        "state": "measured", "url": public, "status": response.status, "final_url": final,
        "chain": [list(hop) for hop in chain],
        "x_robots_tag": response.headers.get("x-robots-tag"),
        "content_type": content_type, "bytes": len(response.body),
    }
    facts.update(_facts(extract(response.text() if is_html else "", final)))
    return facts


def _header_directives(value: str) -> set[str]:
    """Directives of X-Robots-Tag that apply to the general search crawlers."""
    found: set[str] = set()
    agent = None
    for part in value.lower().split(","):
        name, sep, rest = part.strip().partition(":")
        if sep and name not in ("max-snippet", "max-image-preview", "max-video-preview",
                                "unavailable_after"):
            agent, part = name, rest
        if agent in (None, "googlebot", "bingbot"):
            found.add(part.strip())
    return found


def noindex_sources(facts: dict) -> list[str]:
    """Where a noindex comes from: "meta" and/or "header"."""
    found = []
    metas = [facts.get("robots_meta") or "", *(facts.get("agent_meta") or {}).values()]
    if any({"noindex", "none"} & {d.strip() for d in m.lower().split(",")} for m in metas):
        found.append("meta")
    if {"noindex", "none"} & _header_directives(facts.get("x_robots_tag") or ""):
        found.append("header")
    return found


def indexable(facts: dict) -> tuple[bool, list[str]]:
    """200 without redirect, no noindex, canonical absent or pointing at itself."""
    if facts.get("state") == "not_read":
        return False, [f"not read: {facts.get('reason')}"]
    reasons = []
    if facts.get("chain"):
        reasons.append(f"redirects to {facts['final_url']}")
    if facts.get("status") != 200:
        reasons.append(f"status {facts.get('status')}")
    reasons += [f"noindex in {source}" for source in noindex_sources(facts)]
    canonical = facts.get("canonical")
    if canonical and canonical_form(canonical) != canonical_form(facts["final_url"]):
        reasons.append(f"canonical points at {canonical}")
    if facts.get("canonical_count", 0) > 1:
        reasons.append("more than one canonical link")
    return not reasons, reasons
