"""Served health: sitemap files, sitemap pages that contradict their listing,
and a backend that fails while answering 200 (IDX-02, IDX-03, IDX-05, IDX-10).
"""

from __future__ import annotations

import re

from .. import live
from ..commands import site as site_cmd
from . import Context, Page, check, finding

_ERROR = re.compile(
    r"internal server error|something went wrong|application error|service unavailable|"
    r"an (unexpected )?error (has )?occurred|failed to (load|fetch)|could not (be )?load|"
    r"database (connection )?error|bad gateway|gateway time-?out|page not found|"
    r"\berror 50\d\b", re.IGNORECASE)
SHORT_PAGE = 150  # words; above this an error phrase in the body is just prose


@check("sitemaps", "IDX-05", "IDX-10", "LCH-03")
def sitemap_files(context: Context) -> list[dict]:
    """Every child is read, not empty, within limits, with believable dates."""
    result = context.sitemaps
    _, other = site_cmd._by_family(context.contract, context.view, result)
    rows = site_cmd._sitemap_findings(context.view, result, other, context.today)
    out = [finding("sitemaps", row["level"], row["message"], url=row["url"], catalog=row["id"])
           for row in rows]
    if context.contract.stage == "prelaunch" and not result.urls:
        out.append(finding("sitemaps", "fail", "no sitemap URL: the launch has nothing to submit",
                           url=context.view.public_origin + "/sitemap.xml", catalog="LCH-03"))
    return out


@check("listed_pages", "IDX-02", "IDX-03")
def listed_pages(context: Context) -> list[dict]:
    """A page in a sitemap is 200, indexable and its own canonical; noindex is
    expected only while the site is closed before launch."""
    closed = context.contract.stage == "prelaunch"
    out = []
    for page in context.sample:
        def add(level, message, catalog):
            out.append(finding("listed_pages", level, message, url=page.url, catalog=catalog,
                               family=page.family))

        if not page.read:
            out.append(finding("listed_pages", "warn", f"not read: {page.facts['reason']}",
                               url=page.url, family=page.family, state="not_read"))
            continue
        if page.status >= 500:
            add("fail", f"sitemap URL answers {page.status}", "IDX-03")
            continue
        _, reasons = live.indexable(page.facts)
        for reason in reasons:
            if not (closed and reason.startswith("noindex")):
                add("fail", f"listed in the sitemap but not indexable: {reason}", "IDX-02")
    return out


def error_signs(page: Page, sibling_types: set[str]) -> list[str]:
    """Why a 200 answer looks like a failed backend."""
    signs = []
    if not page.words:
        signs.append("no main text")
    heading = " ".join([page.facts.get("title") or "", *page.facts.get("h1", [])])
    found = _ERROR.search(heading) or (_ERROR.search(page.text) if page.words < SHORT_PAGE else None)
    if found:
        signs.append(f"error text {found[0]!r}")
    missing = sibling_types - set(page.facts.get("jsonld_types", []))
    if missing:
        signs.append(f"no {', '.join(sorted(missing))} markup that sibling pages have")
    return signs


@check("degraded", "IDX-03")
def degraded_backend(context: Context) -> list[dict]:
    out = []
    for family, pages in context.sample_by_family().items():
        good = [p for p in pages if p.ok]
        for page in good:
            others = [set(p.facts.get("jsonld_types", [])) for p in good if p is not page]
            # Only a named family promises the same markup on every page.
            common = set.intersection(*others) if family and len(others) >= 2 else set()
            signs = error_signs(page, common)
            if signs:
                level = "warn" if all("markup" in s for s in signs) else "fail"
                out.append(finding("degraded", level, f"200 but looks degraded: {'; '.join(signs)}",
                                   url=page.url, catalog="IDX-03", family=family))
    return out
