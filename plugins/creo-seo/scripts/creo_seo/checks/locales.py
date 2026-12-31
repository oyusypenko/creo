"""Locale versions: existence, hreflang, lang, untranslated copies (LOC-01, LOC-02).

Alternates are read from the HTML head only. Alternates that a site declares
only in a sitemap or a response header are reported as not read.
"""

from __future__ import annotations

import re
from urllib.parse import urlsplit, urlunsplit

from .. import live
from . import Context, Page, check, finding

_CODE = re.compile(r"^(x-default|[a-z]{2,3}(-[a-z]{4})?(-([a-z]{2}|\d{3}))?)$", re.IGNORECASE)


def default_locale(contract) -> str | None:
    return contract.data["site"].get("default_locale") or (contract.locales or [None])[0]


def locale_of(url: str, contract) -> str | None:
    """The locale named by the first path segment, else the default locale."""
    first = urlsplit(url).path.strip("/").split("/")[0].lower()
    for locale in contract.locales:
        if locale.lower() == first:
            return locale
    return default_locale(contract)


def with_locale(url: str, locale: str, contract) -> str:
    """The same page under another locale, by path prefix."""
    parts = urlsplit(url)
    segments = parts.path.lstrip("/").split("/")
    if segments[0].lower() in {l.lower() for l in contract.locales}:
        segments = segments[1:]
    if locale != default_locale(contract):
        segments = [locale, *segments]
    return urlunsplit((parts.scheme, parts.netloc, "/" + "/".join(segments), "", ""))


def _same(a: str, b: str) -> bool:
    return live.canonical_form(a) == live.canonical_form(b)


def _primary(code: str) -> str:
    return code.split("-")[0].lower()


def _page_findings(context: Context, page: Page) -> list[dict]:
    contract = context.contract
    out = []

    def add(level, message, catalog="LOC-01", state="measured"):
        out.append(finding("locales", level, message, url=page.url, catalog=catalog,
                           family=page.family, state=state))

    locale = locale_of(page.url, contract)
    facts = page.facts
    lang = facts.get("lang")
    if not lang:
        add("warn", "the html element has no lang attribute", "LOC-02")
    elif locale and _primary(lang) != _primary(locale):
        add("fail", f"html lang is {lang!r} on a {locale} page", "LOC-02")
    canonical = facts.get("canonical")
    if canonical and not _same(canonical, page.url):
        add("fail", f"the canonical names another address: {canonical}")
    family = next((f for f in contract.families if f.id == page.family), None)
    wanted = (family.locales if family and family.locales else contract.locales)
    alternates = dict(facts.get("hreflang", []))
    if not alternates:
        if len(wanted) > 1:
            add("warn", "no hreflang in the HTML; sitemap and header alternates are not read",
                state="not_read")
        return out
    for code in alternates:
        if not _CODE.match(code):
            add("fail", f"hreflang {code!r} is not a language or language-region code")
    if "x-default" not in {c.lower() for c in alternates}:
        add("warn", "hreflang has no x-default")
    if not any(_same(url, page.url) for url in alternates.values()):
        add("fail", "hreflang does not list the page itself")
    for code, url in alternates.items():
        if _same(url, page.url):
            continue
        if not context.view.is_site(url):
            add("warn", f"hreflang {code} points off the site: {url}")
            continue
        other = context.page(url)
        if not other.read:
            add("warn", f"hreflang {code} was not read: {url}", state="not_read")
        elif not other.ok:
            add("fail", f"hreflang {code} points at {url}, which answers {other.status}"
                + (" after a redirect" if other.facts.get("chain") else ""))
        else:
            if live.noindex_sources(other.facts) and contract.stage != "prelaunch":
                add("fail", f"hreflang {code} points at a noindex page: {url}")
            if not any(_same(u, page.url) for c, u in other.facts.get("hreflang", [])
                       if c.lower() != "x-default"):
                add("fail", f"hreflang is not reciprocal: {url} does not list this page back")
            if other.facts.get("canonical") and not _same(other.facts["canonical"], url):
                add("fail", f"hreflang {code} points at {url}, whose canonical is another address")
    listed = {_primary(c) for c in alternates if c.lower() != "x-default"}
    for missing in wanted:
        if _primary(missing) in listed or missing == locale:
            continue
        other = context.page(with_locale(page.url, missing, contract))
        if other.ok and not live.noindex_sources(other.facts):
            add("fail", f"the {missing} version exists ({other.url}) but hreflang does not list it")
        else:
            add("info", f"no {missing} version: not listed and {other.url} is not an indexable "
                "page", state="measured" if other.read else "not_read")
    return out


def _untranslated(context: Context, page: Page) -> list[dict]:
    """Main text equal to the default-locale page means it was not translated."""
    contract = context.contract
    locale, base = locale_of(page.url, contract), default_locale(contract)
    if not locale or not base or _primary(locale) == _primary(base):
        return []
    original = context.page(with_locale(page.url, base, contract))
    if not (page.ok and original.ok and page.text) or page.text != original.text:
        return []
    return [finding("locales", "fail", f"the {locale} page has the same main text as "
                    f"{original.url}: untranslated copy", url=page.url, catalog="LOC-02",
                    family=page.family)]


@check("locales", "LOC-01", "LOC-02", modules=("locales",))
def locale_versions(context: Context) -> list[dict]:
    out = []
    for page in context.sample:
        if page.ok:
            out += _page_findings(context, page) + _untranslated(context, page)
    return out
