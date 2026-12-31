"""Content checks a script can do on served pages: raw HTML assertions, thin and
repeated pages inside a family, placeholders and translation leftovers
(CRW-06, IDX-08, CNT-01, CNT-03, CNT-04, CNT-07).

The ratios below are engine heuristics that pick pages to read; no search
engine publishes them.
"""

from __future__ import annotations

import re
from itertools import combinations
from statistics import median

from . import Context, check, finding
from .locales import default_locale, locale_of

THIN_RATIO = 0.5  # of the family's median main-text words
MIN_MEDIAN = 20  # words; below this a ratio says nothing
SHINGLE = 5

_PLACEHOLDER = re.compile(
    r"(?<![\w-])(TODO|TBD|FIXME|XXX)(?![\w-])|(?i:lorem ipsum)|\{\{[^{}\n]{0,60}\}\}|"
    r"\$\{[\w.]+\}|\[(?i:insert|your|placeholder)[^\]\n]{0,40}\]")
_RAW_KEY = re.compile(r"(?<![\w./-])(?:common|home|nav|errors?|buttons?|page|meta|form|footer|"
                      r"header)(?:\.[a-z0-9_]+){2,}(?![\w-])")
_MODEL = re.compile(r"(?i)as an ai language model|i(?: a|')m sorry, but i (?:can|am)|"
                    r"i cannot (?:assist|help) with|here(?: is|'s) the translation|"
                    r"certainly! here")


@check("raw_html", "CRW-06", "CNT-04")
def raw_html(context: Context) -> list[dict]:
    """A fetcher that runs no script finds title, canonical, one h1 and text."""
    out = []
    for page in context.sample:
        if not page.ok:
            continue
        facts = page.facts

        def add(level, message, catalog="CRW-06"):
            out.append(finding("raw_html", level, message, url=page.url, catalog=catalog,
                               family=page.family))

        if not facts.get("title"):
            add("fail", "no title in the served HTML")
        if not facts.get("canonical"):
            add("warn", "no canonical link in the served HTML")
        for name in facts.get("outside_head", []):
            add("warn", f"the {name} is outside head")
        if len(facts.get("h1", [])) != 1:
            add("warn", f"{len(facts.get('h1', []))} h1 headings, expected one")
        for error in facts.get("jsonld_errors", []):
            add("warn", f"JSON-LD does not parse: {error}", "CNT-04")
    return out


@check("served_basics")
def served_basics(context: Context) -> list[dict]:
    """A meta description, a viewport tag and alt attributes on content images.

    A missing title is reported by raw_html. No catalog entry covers these.
    """
    out = []
    for page in context.sample:
        if not page.ok or "html" not in (page.facts.get("content_type") or "html").lower():
            continue
        facts = page.facts

        def add(message):
            out.append(finding("served_basics", "warn", message, url=page.url, family=page.family))

        if not facts.get("meta_description"):
            add("no meta description in the served HTML")
        if not facts.get("viewport"):
            add("no viewport meta tag")
        missing = facts.get("images_without_alt", 0)
        total = missing + facts.get("images_with_alt", 0)
        if missing:
            add(f"{missing} of {total} images in the main content have no alt attribute "
                f"({missing / total:.0%})")
    return out


@check("thin_pages", "IDX-08")
def thin_pages(context: Context) -> list[dict]:
    out = []
    for family, pages in context.sample_by_family().items():
        good = [p for p in pages if p.ok]
        if family is None or len(good) < 3:
            continue
        middle = median(p.words for p in good)
        if middle < MIN_MEDIAN:
            continue
        for page in good:
            if page.words < THIN_RATIO * middle:
                out.append(finding(
                    "thin_pages", "warn", f"{page.words} words of main text; the family's median "
                    f"is {middle:g}", url=page.url, catalog="IDX-08", family=family,
                    state="sampled", n=len(good)))
    return out


@check("duplicate_heads")
def duplicate_heads(context: Context) -> list[dict]:
    """Two pages of one family do not share a title or a description."""
    out = []
    for family, pages in context.sample_by_family().items():
        good = [p for p in pages if p.ok]
        for key, label in (("title", "title"), ("meta_description", "meta description")):
            seen: dict[str, list[str]] = {}
            for page in good:
                if page.facts.get(key):
                    seen.setdefault(page.facts[key], []).append(page.url)
            for value, urls in seen.items():
                if len(urls) > 1:
                    out.append(finding(
                        "duplicate_heads", "warn", f"{len(urls)} pages share the {label} "
                        f"{value[:80]!r}", url=urls[0], family=family, state="sampled",
                        n=len(good), evidence=" ".join(urls[:5])))
    return out


def _shingles(text: str) -> set[tuple[str, ...]]:
    words = text.lower().split()
    return {tuple(words[i:i + SHINGLE]) for i in range(len(words) - SHINGLE + 1)}


@check("shared_text", "CNT-01", modules=("programmatic",))
def shared_text(context: Context) -> list[dict]:
    """How much of their text the pages of one family share; no threshold."""
    out = []
    for family, pages in context.sample_by_family().items():
        sets = [s for s in (_shingles(p.text) for p in pages if p.ok) if s]
        if family is None or len(sets) < 2:
            continue
        overlap = median(len(a & b) / len(a | b) for a, b in combinations(sets, 2))
        out.append(finding(
            "shared_text", "info", f"median overlap of {SHINGLE}-word runs between two pages: "
            f"{overlap:.0%}", url=pages[0].url, catalog="CNT-01", family=family,
            state="sampled", n=len(sets)))
    return out


@check("leftovers", "CNT-03", "CNT-07")
def leftovers(context: Context) -> list[dict]:
    """Placeholders, raw translation keys and model messages in served text."""
    out = []
    localised = context.contract.has_module("locales")
    for page in context.sample:
        if not page.ok:
            continue
        text = "\n".join([page.facts.get("title") or "",
                          page.facts.get("meta_description") or "", page.text])
        translated = localised and locale_of(page.url, context.contract) != default_locale(context.contract)
        for pattern, label in ((_PLACEHOLDER, "placeholder"), (_RAW_KEY, "raw translation key"),
                               (_MODEL, "model message")):
            found = pattern.search(text)
            if found:
                out.append(finding(
                    "leftovers", "fail", f"{label} in the served page: {found[0]!r}", url=page.url,
                    catalog="CNT-07" if translated else "CNT-03", family=page.family))
    return out
