"""doctor: every family pattern matches a URL of its sitemap; no two patterns overlap.

The sitemaps are read locally only: from ``repo.commands.local_url`` when it
answers, else from files under the project's ``public`` or ``site`` folder.
Doctor never asks the public site. Findings are warnings, never failures.
"""

from __future__ import annotations

import dataclasses
import re
from urllib.parse import urlsplit

from .. import live, sitemaps
from ..doctor import Check
from ..fetch import FetchError, FetchRefused

TIMEOUT = 3.0
FOLDERS = ("public", "site", ".")
ROOT = "/sitemap.xml"


def _from_server(contract) -> list:
    base = contract.repo.get("commands", {}).get("local_url")
    if not base:
        return []
    try:
        view = live.View(contract, base)
    except FetchRefused:
        return []
    if not view.local:
        return []
    view.policy = dataclasses.replace(view.policy, timeout=TIMEOUT)

    def fetcher(url: str) -> bytes:
        try:
            response, _ = live.get(url, view, max_bytes=sitemaps.MAX_BYTES)
        except (FetchRefused, FetchError) as exc:
            raise sitemaps.SitemapFetchError(str(exc)) from None
        if response.status != 200:
            raise sitemaps.SitemapFetchError(f"HTTP {response.status}", response.status)
        return response.body

    return sitemaps.read(view.public_origin + ROOT, fetcher).urls


def _from_files(contract) -> list:
    root = contract.root.resolve()
    for folder in FOLDERS:
        base = (root / folder).resolve()

        def fetcher(url: str) -> bytes:
            path = (base / urlsplit(url).path.lstrip("/")).resolve()
            if not path.is_relative_to(root) or not path.is_file():
                raise sitemaps.SitemapFetchError("no such file")
            return path.read_bytes()

        found = sitemaps.read(contract.url.rstrip("/") + ROOT, fetcher).urls
        if found:
            return found
    return []


def _declared(entries: list, sitemap: str | None) -> list[str] | None:
    """URLs of the family's declared sitemap; None when that file was not among those read."""
    if not sitemap:
        return [e.loc for e in entries]
    wanted = re.escape(urlsplit(sitemap).path).replace(re.escape("{n}"), r"\d+")
    found = [e.loc for e in entries if re.fullmatch(wanted, urlsplit(e.sitemap).path)]
    return found or None


def checks(resolved, options: dict) -> list[Check]:
    contract = resolved.contract
    patterned = [f for f in contract.families if f.pattern]
    if not patterned:
        return []
    entries = _from_server(contract) or _from_files(contract)
    if not entries:
        return [Check("families.patterns", "skip",
                      "no sitemap could be read locally; family patterns not checked")]
    problems = []
    for family in patterned:
        urls = _declared(entries, family.sitemap)
        if urls is None:
            problems.append(f"{family.id}: declared sitemap {family.sitemap} was not read")
        elif not any(re.search(family.pattern, urlsplit(u).path or "/") for u in urls):
            problems.append(f"{family.id}: the pattern matches no URL of "
                            f"{family.sitemap or 'the sitemaps'}")
    overlaps: dict[tuple[str, str], str] = {}
    for entry in entries:
        path = urlsplit(entry.loc).path or "/"
        matched = [f.id for f in patterned if re.search(f.pattern, path)]
        for other in matched[1:]:
            overlaps.setdefault((matched[0], other), entry.loc)
    problems += [f"{a} and {b} both match {url}; the first one wins"
                 for (a, b), url in overlaps.items()]
    if problems:
        return [Check("families.patterns", "warn", "family patterns need a look", problems[:20])]
    return [Check("families.patterns", "ok",
                  f"{len(patterned)} family patterns match {len(entries)} sitemap URLs")]
