"""The same URL fetched as a browser, as the engine and as each crawler.

Rule said in every report: only user-agent rules can be seen from outside.
Rules that act on the sender's address cannot, so a block seen here may not
reach the real crawler and a clean result does not prove the real one passes.
"""

from __future__ import annotations

import re

from .. import live
from . import Context, Page, check, finding
from .robots_policy import choices, matrix

CAVEAT = ("only user-agent rules can be seen from outside; rules that act on the "
          "sender's address cannot")
BROWSER = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
           "Chrome/120.0 Safari/537.36")
MAX_URLS = 5
SIZE_GAP = 0.3  # share of the browser's main text that may differ
_CHALLENGE = re.compile(
    r"just a moment\.\.\.|attention required|access denied|verify (that )?you are (a )?human|"
    r"checking your browser|cf-challenge|challenge-platform|g-recaptcha|h-captcha|"
    r"request blocked|are you a robot", re.IGNORECASE)


def agents() -> list[tuple[str, str]]:
    """(token, class) of every matrix entry that has a user agent of its own."""
    return [(c["token"], c["class"]) for c in matrix()
            if not re.search(r"(?i)control token|does not crawl|token that opts",
                             c["purpose"] + " " + c["notes"])]


def differences(base: Page, other: Page) -> list[str]:
    """What the crawler gets that the browser does not."""
    if not other.read:
        return [f"not read ({other.facts['reason']})"]
    out = []
    if other.status != base.status:
        out.append(f"status {other.status} instead of {base.status}")
    if _CHALLENGE.search(other.body) and not _CHALLENGE.search(base.body):
        out.append("a challenge or block page")
    if out:
        return out
    if live.noindex_sources(other.facts) != live.noindex_sources(base.facts):
        out.append("a different robots directive")
    if other.facts.get("canonical") != base.facts.get("canonical"):
        out.append("a different canonical")
    if base.words and not other.words:
        out.append("no main text")
    elif base.words and abs(other.words - base.words) > SIZE_GAP * base.words:
        out.append(f"main text of {other.words} words instead of {base.words}")
    return out


def _urls(context: Context) -> list[str]:
    home = context.view.public_origin + "/"
    firsts = [pages[0].url for pages in context.sample_by_family().values()]
    if context.only_family:
        return firsts[:MAX_URLS]
    return list(dict.fromkeys([home, *firsts]))[:MAX_URLS]


@check("parity", "CRW-01")
def fetch_as_crawler(context: Context) -> list[dict]:
    chosen = choices(context.contract)
    tokens = [("the engine's default agent", "engine"), *agents()]
    seen: dict[tuple[str, str, str], list[str]] = {}
    out = []
    for url in _urls(context):
        base = context.page(url, BROWSER)
        if not base.read:
            out.append(finding("parity", "warn", f"not read as a browser: {base.facts['reason']}",
                               url=url, family=context.family_of(url), state="not_read"))
            continue
        for token, kind in tokens:
            sent = None if kind == "engine" else f"Mozilla/5.0 (compatible; {token}; +creo-seo check)"
            found = differences(base, context.page(url, sent))
            if found:
                seen.setdefault((url, "; ".join(found), kind), []).append(token)
    for (url, what, kind), names in seen.items():
        if kind == "search":
            level = "fail"
        elif chosen.get(kind) == "block":
            level = "info"
        else:
            level = "warn"
        blocked = "status" in what or "challenge" in what
        out.append(finding(
            "parity", level, f"{', '.join(names)} ({kind}) get {what}; {CAVEAT}", url=url,
            catalog="CRW-01" if blocked and kind == "search" else None,
            family=context.family_of(url)))
    out.append(finding("parity", "info", f"{len(tokens)} agents compared with a browser; {CAVEAT}",
                       url=context.view.public_origin))
    return out
