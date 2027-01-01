"""Registry of script checks and the shared reading of one site.

A check is a function ``(Context) -> list[finding]``. It declares the catalog
ids it can report; ``registry()`` maps each id to its functions. Rules kept
here: every page is requested once per agent, a page that could not be read is
``not_read`` (never an empty page), and every finding names its evidence.
No finding carries a score.
"""

from __future__ import annotations

import hashlib
import importlib
import pkgutil
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from html.parser import HTMLParser
from urllib.parse import urlsplit

from .. import crawl as crawl_module, htmlmeta, live, robots as robots_module
from ..commands import site as site_cmd
from ..fetch import FetchError, FetchRefused

LEVELS = ("fail", "warn", "info")


@dataclass(frozen=True)
class Check:
    name: str
    func: Callable
    ids: tuple[str, ...] = ()
    modules: tuple[str, ...] = ()
    stages: tuple[str, ...] = ()  # empty: every stage
    source: str | None = None  # declaring this capability also switches the check on

    def runs_on(self, contract) -> bool:
        declared = bool(self.source) and (contract.source(self.source) or {}).get(
            "access", "none") != "none"
        return ((declared or set(self.modules) <= contract.modules)
                and (not self.stages or contract.stage in self.stages))


_CHECKS: dict[str, Check] = {}


def check(name: str, *ids: str, modules: tuple[str, ...] = (), stages: tuple[str, ...] = (),
          source: str | None = None):
    """Register a check function under ``name`` and its catalog ids."""
    def add(func):
        _CHECKS[name] = Check(name, func, ids, modules, stages, source)
        return func
    return add


def discover() -> list[Check]:
    """Import every module of this package and return the registered checks."""
    for module in pkgutil.iter_modules(__path__):
        importlib.import_module(f"{__name__}.{module.name}")
    return [_CHECKS[name] for name in sorted(_CHECKS)]


def registry() -> dict[str, list[Check]]:
    """Catalog id -> the checks that can report it."""
    out: dict[str, list[Check]] = {}
    for item in discover():
        for catalog_id in item.ids:
            out.setdefault(catalog_id, []).append(item)
    return out


def finding(name: str, level: str, message: str, *, url: str | None = None,
            catalog: str | None = None, family: str | None = None, state: str = "measured",
            n: int | None = None, evidence: str | None = None) -> dict:
    """One finding in the shape of checks/*.json.

    ``status`` is what the portfolio board reads: only a measured or sampled
    fail or warn counts as an open issue.
    """
    evidence = evidence or url or "the contract"
    digest = hashlib.sha1(f"{message}|{evidence}".encode()).hexdigest()[:8]
    if state in ("measured", "sampled") and level != "info":
        status = "fail" if level == "fail" else "finding"
    else:
        status = state if state in ("not_read", "unavailable") else "info"
    row = {"id": f"{name}:{digest}", "catalog_id": catalog, "level": level, "family": family,
           "state": state, "status": status, "evidence": evidence, "message": message}
    if n is not None:
        row["n"] = n
    return row


# -- main text ---------------------------------------------------------------

_BLOCK = frozenset("p div li h1 h2 h3 h4 h5 h6 td th tr section article br ul ol table".split())
_SKIP = frozenset(("head", "script", "style", "template", "noscript", "svg",
                   "nav", "header", "footer", "aside"))
_VOID = frozenset("area base br col embed hr img input link meta source track wbr".split())


class _Text(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[str] = []
        self.all: list[str] = []
        self.main: list[str] = []

    def _break(self) -> None:
        self.all.append("\n")
        self.main.append("\n")

    def handle_starttag(self, tag, attrs):
        if tag in _BLOCK:
            self._break()
        if tag == "body" and "head" in self.stack:
            del self.stack[self.stack.index("head"):]
        if tag not in _VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag in _BLOCK:
            self._break()
        if tag in self.stack:
            while self.stack.pop() != tag:
                pass

    def handle_data(self, data):
        if _SKIP & set(self.stack):
            return
        self.all.append(data)
        if "main" in self.stack:
            self.main.append(data)


def main_text(html: str) -> str:
    """Visible text without navigation, header, footer and aside, one block per
    line. The content of <main> is used when the page has one."""
    reader = _Text()
    reader.feed(html)
    reader.close()

    def lines(parts: list[str]) -> str:
        rows = (" ".join(row.split()) for row in "".join(parts).split("\n"))
        return "\n".join(row for row in rows if row)

    return lines(reader.main) or lines(reader.all)


# -- pages -------------------------------------------------------------------

@dataclass
class Page:
    url: str  # public URL asked for
    family: str | None
    facts: dict
    text: str = ""
    headers: dict = field(default_factory=dict)
    body: str = ""

    @property
    def read(self) -> bool:
        return self.facts["state"] != "not_read"

    @property
    def status(self) -> int | None:
        return self.facts.get("status")

    @property
    def ok(self) -> bool:
        """200 without a redirect."""
        return self.read and self.status == 200 and not self.facts.get("chain")

    @property
    def words(self) -> int:
        return len(self.text.split())


def read_page(view: live.View, url: str, family: str | None = None,
              user_agent: str | None = None) -> Page:
    """One page with its facts, headers and main text; never raises."""
    try:
        response, chain = live.get(url, view, user_agent=user_agent)
    except FetchRefused as exc:
        return Page(url, family, {"state": "not_read", "reason": exc.code, "url": url})
    except FetchError:
        return Page(url, family, {"state": "not_read", "reason": "network", "url": url})
    content_type = response.headers.get("content-type", "")
    html = response.text() if not content_type or "html" in content_type.lower() else ""
    final = view.to_public(response.final_url)
    facts = {"state": "measured", "url": url, "status": response.status, "final_url": final,
             "chain": [list(hop) for hop in chain],
             "x_robots_tag": response.headers.get("x-robots-tag"),
             "content_type": content_type, "bytes": len(response.body)}
    facts.update(live._facts(htmlmeta.extract(html, final)))
    return Page(url, family, facts, main_text(html), response.headers, html)


class Context:
    """The site as one audit sees it; every read is cached."""

    def __init__(self, resolved, view: live.View, *, today: date, family: str | None = None,
                 sample: int = 10, max_pages: int = 100) -> None:
        self.resolved = resolved
        self.contract = resolved.contract
        self.view = view
        self.today = today
        self.only_family = family
        self.sample_size = sample
        self.max_pages = max_pages
        self.cache: dict = {}
        self._pages: dict[tuple[str, str | None], Page] = {}

    def origin(self, host: str) -> str:
        """https://host, or the site's own origin for its main host."""
        main = urlsplit(self.view.public_origin)
        return self.view.public_origin if host == main.hostname else f"{main.scheme}://{host}"

    def hosts(self) -> list[str]:
        """Concrete contract hosts. A local run can only show the main one."""
        if self.view.local:
            return [urlsplit(self.view.public_origin).hostname]
        return [h for h in self.contract.hosts if not h.startswith("*.")]

    def family_of(self, url: str) -> str | None:
        family = self.contract.family_for(url)
        return family.id if family else None

    def page(self, url: str, agent: str | None = None) -> Page:
        key = (url, agent)
        if key not in self._pages:
            self._pages[key] = read_page(self.view, url, self.family_of(url), agent)
        return self._pages[key]

    def robots(self, host: str) -> tuple[int | None, robots_module.Robots | None, str]:
        """(status, parsed file when 200, URL); status None when nothing answered."""
        url = self.origin(host) + "/robots.txt"
        key = ("robots", url)
        if key not in self.cache:
            try:
                response, _ = live.get(url, self.view)
                parsed = robots_module.parse(response.text()) if response.status == 200 else None
                self.cache[key] = (response.status, parsed, url)
            except (FetchRefused, FetchError):
                self.cache[key] = (None, None, url)
        return self.cache[key]

    def no_pages(self, host: str) -> str | None:
        """Why this host may stay closed to crawlers, or None when it has pages to show."""
        key = ("no_pages", host)
        if key not in self.cache:
            why = live.serves_no_pages(self.contract, self.view, host)
            if why and host.lower() not in self.contract.closed_hosts and any(
                    urlsplit(e.loc).hostname == host.lower() for e in self.sitemaps.urls):
                why = None  # a sitemap lists pages on it
            self.cache[key] = why
        return self.cache[key]

    @property
    def sitemaps(self):
        if "sitemaps" not in self.cache:
            roots = site_cmd._sitemap_roots(self.view, None)
            self.cache["sitemaps"] = site_cmd._read_sitemaps(self.view, roots, 500_000)
        return self.cache["sitemaps"]

    @property
    def listed(self) -> dict[str | None, list[str]]:
        """Sitemap URLs on contract hosts, by family (None: no family)."""
        out: dict[str | None, list[str]] = {}
        for entry in self.sitemaps.urls:
            if self.view.is_site(entry.loc):
                out.setdefault(self.family_of(entry.loc), []).append(entry.loc)
        return out

    @property
    def sample(self) -> list[Page]:
        """``sample_size`` sitemap pages per family, spread evenly; repeatable."""
        if "sample" not in self.cache:
            picked = []
            for family, urls in self.listed.items():
                if self.only_family in (None, family):
                    picked += site_cmd._sample(urls, self.sample_size)
            self.cache["sample"] = [self.page(url) for url in picked]
        return self.cache["sample"]

    def sample_by_family(self) -> dict[str | None, list[Page]]:
        out: dict[str | None, list[Page]] = {}
        for page in self.sample:
            out.setdefault(page.family, []).append(page)
        return out

    def crawl(self):
        """A bounded crawl; robots.txt is ignored only for a local pre-launch run."""
        if "crawl" not in self.cache:
            ignore = self.view.local and self.contract.stage == "prelaunch"
            self.cache["crawl"] = crawl_module.crawl(
                self.view, max_pages=self.max_pages, ignore_robots=ignore)
        return self.cache["crawl"]
