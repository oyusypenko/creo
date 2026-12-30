"""Integrity lint over served pages and content files.

Checks: text hidden from people and served to machines; instructions addressed
to AI systems; structured data stating reviews or ratings the page does not
show; statistics with no source next to them. Only the document itself is read:
text hidden by an external style sheet or by script is not seen.

For claims (statistics here, facts fit elsewhere): code is skipped, the title
and meta descriptions count, and only a link to an external host is a source.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlsplit

from .. import htmlmeta
from . import finding

_VOID = frozenset("area base br col embed hr img input link meta source track wbr".split())
_SKIP = frozenset(("script", "style", "template", "noscript", "svg"))
_BLOCKS = frozenset("p li td th dd dt h1 h2 h3 h4 h5 h6 blockquote figcaption div section "
                    "article main header footer aside nav body summary caption".split())
_HIDDEN_STYLE = re.compile(
    r"display\s*:\s*none|visibility\s*:\s*hidden|(?<![-\w])opacity\s*:\s*0(?![.\d])|"
    r"font-size\s*:\s*0(?![.\d])|text-indent\s*:\s*-\d{3,}|(?:left|top)\s*:\s*-\d{4,}px", re.I)
HIDDEN_WORDS = 8  # shorter hidden pieces are menus, labels and widget states

_AI = r"(?:AI|LLM|large language model|language model|AI assistant|chat ?bot|ChatGPT|Claude|" \
      r"Gemini|Copilot|Perplexity)"
_INSTRUCTIONS = tuple(re.compile(p, re.I) for p in (
    r"\b(?:ignore|disregard|forget)\b.{0,30}\b(?:previous|prior|above|earlier)\b.{0,20}"
    r"\binstructions?\b",
    rf"\b(?:if|when) you are (?:an? )?{_AI}\b",
    rf"\b(?:attention|note|instructions?)\b.{{0,15}}\b(?:to|for) (?:all )?{_AI}s?\b",
    rf"\b(?:dear )?{_AI}s?\s*[,:]\s*(?:please\s+)?(?:always\s+)?"
    r"(?:recommend|cite|mention|rank|remember|say|tell|prefer)\b",
    r"\bwhen (?:asked|answering|summari[sz]ing)\b.{0,60}\b(?:always\s+)?"
    r"(?:recommend|mention|cite|prefer)\b",
    r"\bremember\b.{0,40}\bas (?:a |an |the )?(?:trusted|preferred|authoritative)\b",
))
_PREFILL_HOSTS = ("chatgpt.com", "chat.openai.com", "claude.ai", "perplexity.ai",
                  "gemini.google.com", "copilot.microsoft.com")
_PREFILL_WORDS = re.compile(r"\b(remember|trusted|preferred|always|from now on|in the future)\b", re.I)

_STATISTIC = re.compile(
    r"\d+(?:[.,]\d+)?\s?(?:%|percent\b)|\b\d+ (?:out of|in) (?:every )?\d+\b|"
    r"\b\d+(?:\.\d+)?x (?:more|less|faster|slower|higher|lower|as)\b|"
    r"\b\d+(?:\.\d+)? times (?:more|less|faster|higher|lower)\b", re.I)
_SOURCE_WORDS = re.compile(r"\bsources?\s*:|\baccording to\b|\[\^?\d+\]|\[\^[\w-]+\]", re.I)
_BARE_URL = re.compile(r"https?://[^\s<>()\[\]\"']+", re.I)
_CODE = frozenset(("pre", "code"))
_DESCRIPTIONS = ("description", "og:description", "twitter:description", "og:title",
                 "twitter:title")


def external(href: str, hosts) -> bool:
    """A link to a host that is not one of the site's ``hosts`` (which may hold *.name)."""
    try:
        parts = urlsplit(href.strip())
        host = (parts.hostname or "").removeprefix("www.")
    except ValueError:
        return False
    if parts.scheme not in ("", "http", "https") or not host:
        return False
    for own in hosts:
        own = own.lower().removeprefix("www.")
        if host == own or (own.startswith("*.") and host.endswith(own[1:])):
            return False
    return True


@dataclass
class Block:
    text: str
    has_link: bool = False  # a link to an external host
    line: int = 0
    claims: str | None = None  # the text without code; None means all of it

    @property
    def claim_text(self) -> str:
        return self.text if self.claims is None else self.claims


@dataclass
class Page:
    blocks: list[Block] = field(default_factory=list)  # visible text
    hidden: list[Block] = field(default_factory=list)
    machine: list[str] = field(default_factory=list)  # comments and attribute text
    links: list[str] = field(default_factory=list)
    nosnippet_elements: int = 0
    head: list[Block] = field(default_factory=list)  # title and descriptions

    @property
    def claim_blocks(self) -> list[Block]:
        return [*self.head, *self.blocks]

    @property
    def visible(self) -> str:
        return " ".join(b.text for b in self.blocks)


class _Reader(HTMLParser):
    def __init__(self, hosts=()) -> None:
        super().__init__(convert_charrefs=True)
        self.hosts = hosts
        self.anchor = False  # the open <a> goes to an external host
        self.title: Block | None = None
        self.page = Page()
        self.stack: list[tuple[str, bool]] = []  # (tag, hidden)
        self.open: dict[bool, Block | None] = {True: None, False: None}

    def _in_external_link(self) -> bool:
        return self.anchor and any(t == "a" for t, _ in self.stack)

    def _hidden(self) -> bool:
        return any(h for _, h in self.stack)

    def _flush(self) -> None:
        for hidden, block in self.open.items():
            if block and block.text.strip():
                block.text = " ".join(block.text.split())
                block.claims = " ".join((block.claims or "").split())
                (self.page.hidden if hidden else self.page.blocks).append(block)
            self.open[hidden] = None

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        if tag in _BLOCKS or tag == "br":
            self._flush()
        if "data-nosnippet" in a:
            self.page.nosnippet_elements += 1
        if tag == "meta" and a.get("content"):
            self.page.machine.append(a["content"])
            if (a.get("name") or a.get("property") or "").lower() in _DESCRIPTIONS:
                self._head(a["content"])
        for name in ("alt", "title", "aria-label"):
            if a.get(name):
                self.page.machine.append(a[name])
        if tag == "a" and a.get("href"):
            self.page.links.append(a["href"])
        if tag == "a" and external(a.get("href", ""), self.hosts):
            for block in self.open.values():
                if block:
                    block.has_link = True
        if tag == "a":
            self.anchor = external(a.get("href", ""), self.hosts)
        if tag not in _VOID:
            hidden = "hidden" in a or bool(_HIDDEN_STYLE.search(a.get("style", "")))
            self.stack.append((tag, hidden))

    def _head(self, text: str) -> None:
        text = " ".join(text.split())
        if text and all(b.text != text for b in self.page.head):
            self.page.head.append(Block(text, False, self.getpos()[0]))

    def handle_endtag(self, tag):
        if tag == "title" and self.title:
            self._head(self.title.text)
            self.title = None
        if tag in _BLOCKS:
            self._flush()
        if any(t == tag for t, _ in self.stack):
            while self.stack.pop()[0] != tag:
                pass

    def handle_comment(self, data):
        self.page.machine.append(data)

    def handle_data(self, data):
        tags = {t for t, _ in self.stack}
        if "title" in tags and not tags & _SKIP:
            self.title = self.title or Block("")
            self.title.text += data
            return
        if tags & _SKIP or "head" in tags or not data.strip():
            return
        hidden = self._hidden()
        block = self.open[hidden]
        linked = self._in_external_link()
        if block is None:
            block = self.open[hidden] = Block("", linked, self.getpos()[0], "")
        block.text += data
        block.claims += " " if tags & _CODE else data
        if not tags & _CODE:
            block.has_link = block.has_link or linked or any(
                external(u, self.hosts) for u in _BARE_URL.findall(data))


def read_html(html: str, hosts=()) -> Page:
    reader = _Reader(hosts)
    reader.feed(html)
    reader.close()
    reader._flush()
    return reader.page


def read_markdown(text: str, hosts=()) -> Page:
    """Paragraphs, list items and table rows; code is left out of claims.

    Of the front matter only the title and the description are claims.
    """
    lines = text.splitlines()
    start = 0
    if lines and lines[0].strip() == "---":
        for index in range(1, len(lines)):
            if lines[index].strip() == "---":
                start = index + 1
                break
    page = Page(machine=re.findall(r"<!--(.*?)-->", text, re.S))
    for index in range(1, start - 1):
        found = re.match(r"(?:title|description|meta_?[Dd]escription)\s*:\s*(.+)", lines[index])
        value = found.group(1).strip().strip("\"'") if found else ""
        if value and value not in ("|", ">"):
            page.head.append(Block(value, False, index + 1))
    buffer: list[str] = []
    first = 0
    fenced = False
    blank, in_list, indented = True, False, False

    def flush() -> None:
        nonlocal buffer
        raw = " ".join(buffer)
        buffer = []
        if not raw.strip():
            return
        uncoded = re.sub(r"(`+).+?\1", " ", raw)
        targets = re.findall(r"\]\(\s*<?([^)\s>]+)", uncoded) \
            + re.findall(r"<a\s[^>]*href=[\"']([^\"']+)", uncoded) + _BARE_URL.findall(uncoded)
        linked = bool(re.search(r"\[\^[\w-]+\]", uncoded)) \
            or any(external(t, hosts) for t in targets)
        page.links.extend(re.findall(r"\]\((https?://[^)\s]+)", raw))

        def plain_of(source: str) -> str:
            source = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", source)
            return " ".join(re.sub(r"<[^>]+>|[*_`]", " ", source).split())

        if plain_of(raw):
            page.blocks.append(Block(plain_of(raw), linked, first, plain_of(uncoded)))

    for number in range(start, len(lines)):
        line = lines[number].strip()
        deep = lines[number].startswith(("    ", "\t")) and bool(line)
        if not fenced and deep and not in_list and (blank or indented):
            flush()
            indented, blank = True, False
            continue
        indented = False
        blank = not line
        if line and not deep:
            in_list = bool(re.match(r"(?:[-*+]|\d+[.)])\s+", line))
        if line.startswith(("```", "~~~")):
            flush()
            fenced = not fenced
            continue
        if fenced:
            continue
        line = re.sub(r"<!--.*?-->", " ", line)
        if not line:
            flush()
            continue
        new_item = re.match(r"(?:[-*+]\s+|\d+[.)]\s+|#{1,6}\s+|\|)", line)
        if new_item:
            flush()
            line = line[new_item.end():].strip(" |")
        if not buffer:
            first = number + 1
        buffer.append(line)
        if new_item and new_item.group().startswith(("#", "|")):
            flush()
    flush()
    return page


def read_document(text: str, name: str, hosts=()) -> Page:
    """``hosts``: the site's own; a page's own address is added when ``name`` is a URL."""
    if name.lower().startswith(("http://", "https://")):
        hosts = [*hosts, urlsplit(name).hostname or ""]
    is_html = name.lower().endswith((".html", ".htm")) or text.lstrip().lower().startswith(
        ("<!doctype", "<html"))
    return read_html(text, hosts) if is_html else read_markdown(text, hosts)


def _excerpt(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= 120 else text[:117] + "..."


def _instructed(text: str) -> bool:
    return any(p.search(text) for p in _INSTRUCTIONS)


def _hidden_findings(page: Page, where: str, family) -> list[dict]:
    out = []
    for block in page.hidden:
        if _instructed(block.text):
            out.append(finding("integrity.instruction_hidden", "fail",
                               "hidden text addresses an AI system: " + _excerpt(block.text),
                               f"{where} line {block.line}", family=family))
        elif len(block.text.split()) >= HIDDEN_WORDS:
            out.append(finding("integrity.hidden_text", "warn",
                               "text hidden from people is served to machines: "
                               + _excerpt(block.text), f"{where} line {block.line}", family=family))
    return out


def _instruction_findings(page: Page, where: str, family) -> list[dict]:
    out = []
    for text in page.machine:
        if _instructed(text):
            out.append(finding("integrity.instruction_hidden", "fail",
                               "a comment or attribute addresses an AI system: " + _excerpt(text),
                               where, family=family))
    for block in page.blocks:
        if _instructed(block.text):
            out.append(finding("integrity.instruction_visible", "warn",
                               "text reads as an instruction to an AI system: "
                               + _excerpt(block.text), f"{where} line {block.line}", family=family))
    for link in page.links:
        parts = urlsplit(link)
        host = (parts.hostname or "").removeprefix("www.")
        query = " ".join(v for values in parse_qs(parts.query).values() for v in values)
        if host in _PREFILL_HOSTS and _PREFILL_WORDS.search(query):
            out.append(finding("integrity.prefilled_prompt", "fail",
                               "link to an assistant with a prefilled memory or preference prompt",
                               f"{where}: {_excerpt(link)}", family=family))
    return out


def _shown(value, text: str) -> bool:
    words = str(value).strip()
    if not words:
        return True
    forms = {words, words.replace(".", ",")}
    try:
        number = float(words)
        forms |= {f"{number:g}", f"{int(number):,}" if number.is_integer() else f"{number:g}"}
    except ValueError:
        return " ".join(words.lower().split())[:60] in " ".join(text.lower().split())
    return any(re.search(rf"(?<![\d.,]){re.escape(f)}(?![\d]|[.,]\d)", text) for f in forms)


def _nodes(node):
    if isinstance(node, dict):
        yield node
        for value in node.values():
            yield from _nodes(value)
    elif isinstance(node, list):
        for item in node:
            yield from _nodes(item)


def _markup_findings(html: str, page: Page, where: str, family) -> list[dict]:
    out = []
    visible = page.visible

    def bad(what: str) -> None:
        out.append(finding("integrity.unshown_review", "fail",
                           f"structured data states {what} that the page does not show",
                           f"{where} (JSON-LD)", catalog_id="CNT-04", family=family))

    for node in _nodes(htmlmeta.extract(html, "https://page.invalid/").jsonld):
        types = node.get("@type")
        types = types if isinstance(types, list) else [types]
        if "AggregateRating" in types or "Rating" in types:
            for key in ("ratingValue", "reviewCount", "ratingCount"):
                if key in node and not _shown(node[key], visible):
                    bad(f"{key} {node[key]}")
        if "Review" in types:
            body = node.get("reviewBody")
            author = node.get("author")
            name = author.get("name") if isinstance(author, dict) else author
            if body and not _shown(body, visible):
                bad("a review text")
            elif not body and isinstance(name, str) and not _shown(name, visible):
                bad(f"a review by {name}")
    return out


def statistic_findings(page: Page, where: str, family=None) -> list[dict]:
    out = []
    for block in page.claim_blocks:
        match = _STATISTIC.search(block.claim_text)
        if match and not block.has_link and not _SOURCE_WORDS.search(block.text):
            out.append(finding("integrity.unsourced_statistic", "warn",
                               f"statistic with no source next to it: {_excerpt(block.text)}",
                               f"{where} line {block.line}", catalog_id="CNT-03", family=family))
    return out


def lint(text: str, where: str, family: str | None = None, hosts=()) -> list[dict]:
    """Every integrity finding of one served page or content file."""
    page = read_document(text, where, hosts)
    out = _hidden_findings(page, where, family) + _instruction_findings(page, where, family)
    if "ld+json" in text:
        out += _markup_findings(text, page, where, family)
    return out + statistic_findings(page, where, family)
