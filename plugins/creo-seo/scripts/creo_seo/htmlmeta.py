"""The facts of one HTML document, read with html.parser only."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from html.parser import HTMLParser
from urllib.parse import urldefrag, urljoin

_VOID = frozenset("area base br col embed hr img input link meta source track wbr".split())
_HIDDEN = frozenset(("script", "style", "template", "noscript", "svg"))
_CHROME = frozenset(("nav", "header", "footer", "aside"))
_HEADINGS = frozenset(("h1", "h2", "h3", "h4", "h5", "h6"))


@dataclass
class PageFacts:
    title: str | None = None
    meta_description: str | None = None
    robots_meta: str | None = None  # name="robots"
    agent_meta: dict[str, str] = field(default_factory=dict)  # name="googlebot" / "bingbot"
    canonical: str | None = None
    canonical_count: int = 0
    hreflang: list[tuple[str, str]] = field(default_factory=list)
    jsonld: list[dict] = field(default_factory=list)
    jsonld_types: set[str] = field(default_factory=set)
    jsonld_errors: list[str] = field(default_factory=list)
    h1: list[str] = field(default_factory=list)
    links: list[str] = field(default_factory=list)
    lang: str | None = None
    viewport: str | None = None
    images_with_alt: int = 0  # <main> when the page has one, else outside the chrome
    images_without_alt: int = 0  # no alt attribute; an empty one counts as with alt
    word_count: int = 0
    has_main_text: bool = False  # words outside navigation, header, footer and headings
    outside_head: list[str] = field(default_factory=list)  # title/canonical found in body


def _clean(parts: list[str]) -> str:
    return " ".join("".join(parts).split())


def collect_types(node, found: set[str]) -> None:
    if isinstance(node, list):
        for item in node:
            collect_types(item, found)
    elif isinstance(node, dict):
        declared = node.get("@type")
        for name in declared if isinstance(declared, list) else [declared]:
            if isinstance(name, str):
                found.add(name)
        for value in node.values():
            collect_types(value, found)


class _Reader(HTMLParser):
    def __init__(self, base_url: str) -> None:
        super().__init__(convert_charrefs=True)
        self.base = base_url
        self.facts = PageFacts()
        self.stack: list[str] = []
        self.buffer: list[str] | None = None  # title or h1 text
        self.capture: str | None = None
        self.script: list[str] | None = None
        self.in_body = False
        self.has_main = False
        self.images = {"main": [0, 0], "page": [0, 0]}  # [with alt, without]

    def _url(self, href: str) -> str | None:
        try:
            absolute = urldefrag(urljoin(self.base, href.strip()))[0]
        except ValueError:
            return None
        return absolute if absolute.lower().startswith(("http://", "https://")) else None

    def handle_starttag(self, tag: str, attrs) -> None:
        a = {name: value or "" for name, value in attrs}
        facts = self.facts
        if tag == "body":
            self.in_body = True
        if tag == "html":
            facts.lang = a.get("lang") or None
        elif tag == "base" and a.get("href"):
            self.base = self._url(a["href"]) or self.base
        elif tag == "meta":
            name = (a.get("name") or "").lower()
            content = a.get("content", "").strip()
            if name == "description" and facts.meta_description is None:
                facts.meta_description = content
            elif name == "viewport":
                facts.viewport = facts.viewport or content or None
            elif name == "robots":
                facts.robots_meta = f"{facts.robots_meta}, {content}" if facts.robots_meta else content
            elif name in ("googlebot", "bingbot"):
                facts.agent_meta[name] = content
        elif tag == "link":
            rel = a.get("rel", "").lower().split()
            url = self._url(a.get("href", "")) if a.get("href") else None
            if "canonical" in rel and url:
                facts.canonical_count += 1
                facts.canonical = facts.canonical or url
                if self.in_body:
                    facts.outside_head.append("canonical")
            elif "alternate" in rel and a.get("hreflang") and url:
                facts.hreflang.append((a["hreflang"], url))
        elif tag == "main":
            self.has_main = True
        elif tag == "img" and not set(self.stack) & _HIDDEN:
            missing = "alt" not in a
            if "main" in self.stack:
                self.images["main"][missing] += 1
            if not set(self.stack) & _CHROME:
                self.images["page"][missing] += 1
        elif tag == "a" and a.get("href"):
            url = self._url(a["href"])
            if url and url not in facts.links:
                facts.links.append(url)
        elif tag == "script" and a.get("type", "").lower() == "application/ld+json":
            self.script = []
        elif tag in ("title", "h1") and self.capture is None:
            if tag == "title" and ("svg" in self.stack or facts.title is not None):
                pass
            else:
                self.capture, self.buffer = tag, []
                if tag == "title" and self.in_body:
                    facts.outside_head.append("title")
        if tag not in _VOID:
            self.stack.append(tag)

    def handle_startendtag(self, tag: str, attrs) -> None:
        self.handle_starttag(tag, attrs)
        if tag not in _VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        if tag == "script" and self.script is not None:
            self._jsonld("".join(self.script))
            self.script = None
        if tag == self.capture:
            text = _clean(self.buffer or [])
            if tag == "title":
                self.facts.title = text
            else:
                self.facts.h1.append(text)
            self.capture = self.buffer = None
        if tag in self.stack:
            while self.stack.pop() != tag:
                pass

    def handle_data(self, data: str) -> None:
        if self.script is not None:
            self.script.append(data)
            return
        if self.buffer is not None:
            self.buffer.append(data)
        open_tags = set(self.stack)
        if open_tags & _HIDDEN or "head" in open_tags or "title" in open_tags:
            return
        words = len(data.split())
        self.facts.word_count += words
        if words and not open_tags & (_CHROME | _HEADINGS | {"a"}):
            self.facts.has_main_text = True

    def _jsonld(self, text: str) -> None:
        try:
            data = json.loads(text.strip())
        except (ValueError, RecursionError) as exc:
            self.facts.jsonld_errors.append(str(exc))
            return
        for block in data if isinstance(data, list) else [data]:
            if isinstance(block, dict):
                self.facts.jsonld.append(block)
                collect_types(block, self.facts.jsonld_types)


def extract(html: str, base_url: str) -> PageFacts:
    """Facts of ``html``; relative links are resolved against ``base_url``."""
    reader = _Reader(base_url)
    reader.feed(html)
    reader.close()
    facts = reader.facts
    facts.images_with_alt, facts.images_without_alt = reader.images[
        "main" if reader.has_main else "page"]
    return facts
