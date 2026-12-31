"""The content gate: deterministic checks of md, mdx and html files.

Each check ends as pass, fail or not-checked with the lines it refers to. What
could not be read is not-checked, never pass. There is no overall figure: the
result is the checks and their counts (reference/content/gate-rules.md).
"""

from __future__ import annotations

import importlib
import re
from dataclasses import dataclass, field
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

from .. import freshness, htmlmeta, live, setup_detect, structured_data
from . import Facts, normalize, patterns

SUFFIXES = (".md", ".mdx", ".html", ".htm")
CHECKS = ("title", "description", "one_h1", "internal_links", "external_links", "claims",
          "to_confirm", "stale_year", "structured_data", "placeholders", "competitor_claims")
CATALOG = {"claims": "CNT-03", "to_confirm": "CNT-05", "stale_year": "CNT-06",
           "placeholders": "CNT-03", "competitor_claims": "CNT-05"}
_PAGE_SUFFIXES = (".html", ".md", ".mdx")
_FENCE = re.compile(r"^[ \t]*(```|~~~).*?(^[ \t]*\1[^\n]*$|\Z)", re.DOTALL | re.MULTILINE)
_LD = re.compile(r"<script\b[^>]*ld\+json[^>]*>(.*?)</script\s*>", re.DOTALL | re.IGNORECASE)
_MD_LINK = re.compile(r"!?\[((?:[^\[\]]|\[[^\]]*\])*)\]\(\s*<?([^()\s>]+(?:\([^()\s]*\))?)>?[^)]*\)")
_HREF = re.compile(r"""\b(?:href|src)\s*=\s*\{?\s*["']([^"']*)["']""")
_URL = re.compile(r"https?://[^\s<>()\[\]\"']+")
_DEFINITION = re.compile(r"^\s{0,3}\[([^\]]+)\]:\s*(\S+)(.*)$")
_META_KEYS = {"title": ("title", "metaTitle", "seoTitle"),
              "description": ("description", "metaDescription")}


class GateError(Exception):
    """The gate cannot run on what it was given."""


@dataclass
class Unit:
    """One paragraph: list items, table rows and headings are units of their own."""

    line: int
    text: str  # markup removed, line breaks kept
    links: list[str] = field(default_factory=list)
    kind: str = "body"  # body | heading | meta


@dataclass
class Doc:
    path: Path
    shown: str
    raw: str
    meta: dict[str, tuple[int, str]] = field(default_factory=dict)
    h1: list[int] = field(default_factory=list)
    units: list[Unit] = field(default_factory=list)
    links: list[tuple[int, str]] = field(default_factory=list)
    scripts: list[tuple[int, str]] = field(default_factory=list)  # JSON-LD blocks
    visible: str = ""  # the source without code and comments


def _blank(text: str, pattern, flags: int = 0) -> str:
    """Remove matches but keep their line breaks."""
    return re.sub(pattern, lambda m: re.sub(r"[^\n]", " ", m[0]), text, flags=flags)


def _line(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def _strip_markup(text: str) -> str:
    text = _MD_LINK.sub(lambda m: m[1] + "\n" * m[0].count("\n"), text)
    text = _blank(text, _URL)
    text = _blank(text, r"\[\^[^\]]+\]|</?[A-Za-z][A-Za-z0-9.-]*(?:\s[^<>]*)?/?>")
    return re.sub(r"\*\*|__|(?<!\w)[*_]|[*_](?!\w)", "", text)


# -- reading ----------------------------------------------------------------

def _front_matter(lines: list[str], doc: Doc) -> int:
    """Read title and description; return the number of front matter lines."""
    if not lines or lines[0].strip() != "---":
        return 0
    for end in range(1, len(lines)):
        if lines[end].strip() in ("---", "..."):
            break
    else:
        return 0
    for index in range(1, end):
        match = re.match(r"(\w+)\s*:\s*(.*)$", lines[index])
        if not match:
            continue
        for name, keys in _META_KEYS.items():
            if match[1] in keys and name not in doc.meta:
                value = match[2].strip()
                if value in ("", ">", "|", ">-", "|-"):
                    folded = []
                    for extra in lines[index + 1:end]:
                        if not extra[:1].isspace():
                            break
                        folded.append(extra.strip())
                    value = " ".join(folded)
                doc.meta[name] = (index + 1, value.strip("\"'"))
    return end + 1


def _markdown(doc: Doc, mdx: bool) -> None:
    lines = doc.raw.split("\n")
    start = _front_matter(lines, doc)
    body = "\n".join([""] * start + lines[start:])
    body = _blank(body, _FENCE)
    body = _blank(body, r"<!--.*?-->|\{/\*.*?\*/\}|`[^`\n]*`", re.DOTALL)
    doc.scripts = [(_line(body, m.start(1)), m[1]) for m in _LD.finditer(body)]
    body = _blank(body, r"<(script|style)\b.*?</\1\s*>", re.DOTALL | re.IGNORECASE)
    if mdx:
        for name, keys in _META_KEYS.items():
            block = re.search(r"^export const metadata\b.*?^\};?", body, re.DOTALL | re.MULTILINE)
            if block and name not in doc.meta:
                found = re.search(rf"""\b(?:{'|'.join(keys)})\s*:\s*(["'`])((?:\\.|(?!\1).)*)\1""",
                                  block[0])
                if found:
                    doc.meta[name] = (_line(body, block.start() + found.start(2)), found[2])
        body = _blank(body, r"^(?:import|export)\b.*?(?=\n[ \t]*\n|\Z)", re.DOTALL | re.MULTILINE)
    doc.visible = "\n".join(lines[:start] + body.split("\n")[start:])

    notes, kept = {}, []
    for number, line in enumerate(body.split("\n"), 1):
        definition = _DEFINITION.match(line)
        if definition:
            key, target = definition[1].lower(), definition[2]
            urls = _URL.findall(definition[2] + definition[3])
            notes[key] = urls[0] if urls else target
            if not key.startswith("^"):
                doc.links.append((number, target))
            line = ""
        kept.append(line)
    body = "\n".join(kept)

    for match in _MD_LINK.finditer(body):
        doc.links.append((_line(body, match.start(2)), match[2]))
    for match in _HREF.finditer(body):
        doc.links.append((_line(body, match.start(1)), match[1]))
    for number, line in enumerate(kept, 1):
        if re.match(r"\s{0,3}#(?!#)\s+\S", line) or re.search(r"<h1\b", line, re.IGNORECASE):
            doc.h1.append(number)
        elif re.match(r"\s{0,3}=+\s*$", line) and number > 1 and kept[number - 2].strip():
            doc.h1.append(number - 1)

    block: list[str] = []

    def flush(first: int, kind: str = "body") -> None:
        if block:
            text = "\n".join(block)
            links = [m[2] for m in _MD_LINK.finditer(text)] + _HREF.findall(text) + _URL.findall(text)
            links += [notes[k.lower()] for k in re.findall(r"\[(\^[^\]]+)\]", text) if k.lower() in notes]
            links += [notes[(m[1] or m[0]).lower()] for m in
                      re.findall(r"\[([^\]^]+)\](?:\[([^\]]*)\])?(?![(:])", text)
                      if (m[1] or m[0]).lower() in notes]
            cleaned = re.sub(r"^\s*(?:(?:\d+[.)]|[-*+>]|#{1,6})[ \t]+)+", "", _strip_markup(text))
            doc.units.append(Unit(first, cleaned, links, kind))
            block.clear()

    first = 0
    for number, line in enumerate(body.split("\n"), 1):
        stripped = line.strip()
        heading = re.match(r"\s{0,3}#{1,6}\s", line)
        if not stripped or re.fullmatch(r"[=|:\- ]+", stripped):
            flush(first)
            continue
        if heading or re.match(r"(?:\d+[.)]|[-*+])\s|\|", stripped):
            flush(first)
        if not block:
            first = number
        block.append(line)
        if heading:
            flush(first, "heading")
        elif stripped.startswith("|"):
            flush(first)
    flush(first)


class _Blocks(HTMLParser):
    """Text blocks of an HTML page with their lines and links."""

    _BLOCK = frozenset("p li tr h1 h2 h3 h4 h5 h6 blockquote figcaption dt dd div section article "
                       "main header footer aside nav table ul ol br body".split())
    _SKIP = frozenset(("script", "style", "template", "noscript", "svg", "pre", "code", "head"))

    def __init__(self, doc: Doc) -> None:
        super().__init__(convert_charrefs=True)
        self.doc = doc
        self.parts: list[str] = []
        self.hrefs: list[str] = []
        self.first = 0
        self.kind = "body"
        self.skip: list[str] = []
        self.row = 0

    def flush(self) -> None:
        text = "".join(self.parts)
        if text.strip():
            lead = len(text) - len(text.lstrip())
            self.doc.units.append(Unit(self.first + text[:lead].count("\n"), text.strip(),
                                       list(self.hrefs), self.kind))
        self.parts, self.hrefs, self.kind = [], [], "body"

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        line = self.getpos()[0]
        if tag == "title":
            self.doc.meta.setdefault("title", (line, ""))
        elif tag == "meta" and a.get("name", "").lower() == "description":
            self.doc.meta.setdefault("description", (line, ""))
        elif tag == "h1":
            self.doc.h1.append(line)
        for name in ("href", "src"):
            if a.get(name) and tag != "link":
                self.doc.links.append((line, a[name]))
                if tag == "a":
                    self.hrefs.append(a[name])
        if tag in self._SKIP:
            self.skip.append(tag)
        elif tag in self._BLOCK and not (self.row and tag != "tr"):
            self.flush()
            if re.fullmatch(r"h[1-6]", tag):
                self.kind = "heading"
        if tag == "tr":
            self.row += 1

    def handle_endtag(self, tag):
        if tag in self.skip:
            while self.skip.pop() != tag:
                pass
        elif tag == "tr":
            self.row = max(0, self.row - 1)
            self.flush()
        elif tag in self._BLOCK and not self.row:
            self.flush()

    def handle_data(self, data):
        if self.skip:
            return
        if not self.parts:
            self.first = self.getpos()[0]
        self.parts.append(data)


def _html(doc: Doc) -> None:
    clean = _blank(doc.raw, r"<!--.*?-->", re.DOTALL)
    doc.visible = _blank(clean, r"<(script|style|pre|code)\b.*?</\1\s*>", re.DOTALL | re.IGNORECASE)
    doc.scripts = [(_line(clean, m.start(1)), m[1]) for m in _LD.finditer(clean)]
    reader = _Blocks(doc)
    reader.feed(clean)
    reader.close()
    reader.flush()
    facts = htmlmeta.extract(doc.raw, "https://file.invalid/")
    for name, value in (("title", facts.title), ("description", facts.meta_description)):
        if value:
            doc.meta[name] = (doc.meta.get(name, (1, ""))[0], value)
        else:
            doc.meta.pop(name, None)


def read(path: Path, shown: str) -> Doc:
    if path.suffix.lower() not in SUFFIXES:
        raise GateError(f"not a content file ({', '.join(SUFFIXES)}): {shown}")
    try:
        raw = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        raise GateError(f"cannot read {shown}: {getattr(exc, 'strerror', None) or 'not UTF-8 text'}") \
            from None
    doc = Doc(path.resolve(), shown, raw.replace("\r\n", "\n"))
    if path.suffix.lower() in (".md", ".mdx"):
        _markdown(doc, path.suffix.lower() == ".mdx")
    else:
        _html(doc)
    return doc


# -- the project's pages ----------------------------------------------------

def _norm(path: str) -> str:
    path = re.sub(r"/index(\.html|\.mdx?)?$|\.(html|mdx?)$", "", unquote(path).rstrip("/"))
    return path or "/"


class Routes:
    """Which internal paths the project's files can answer."""

    def __init__(self, root: Path, contract, extra: list[str]):
        self.root = root.resolve()
        self.contract = contract
        found = setup_detect.detect(self.root)["routes"]
        self.static = {_norm(r["path"]) for r in found if not r["dynamic"]}
        self.dynamic = [self._pattern(r["path"]) for r in found if r["dynamic"]]
        self.extra = {_norm(p) for p in extra}
        tops = [Path(r["file"]).parent for r in found
                if r["router"] == "static" and r["path"] == "/"]
        self.bases = [self.root, *(self.root / t for t in [*tops, "public", "static"])]

    @staticmethod
    def _pattern(path: str) -> re.Pattern:
        parts = []
        for segment in path.strip("/").split("/"):
            if segment.startswith("[[..."):
                parts.append("(?:/.*)?")
            elif segment.startswith("[..."):
                parts.append("/.+")
            else:
                parts.append("/" + re.sub(r"\\\[[^\]]*?\\\]", "[^/]+", re.escape(segment)))
        return re.compile("".join(parts) + "/?")

    def file(self, base: Path, relative: str) -> bool:
        target = base / unquote(relative).strip("/")
        if not target.resolve().is_relative_to(self.root):
            return False
        if target.is_file():
            return True
        if target.is_dir():
            return any((target / f"index{s}").is_file() for s in _PAGE_SUFFIXES)
        return any(target.with_name(target.name + s).is_file() for s in _PAGE_SUFFIXES)

    def state(self, path: str, near: Path) -> str:
        """exists | missing | unverifiable, for a root-relative path."""
        wanted = _norm(path)
        if wanted == "/" or wanted in self.static or wanted in self.extra:
            return "exists"
        ancestors = [p for p in near.parents if p.is_relative_to(self.root)]
        if any(self.file(base, path) for base in [*self.bases, *ancestors]):
            return "exists"
        if any(rule.fullmatch(path) for rule in self.dynamic):
            return "unverifiable"
        family = self.contract.family_for(path)
        if family:
            siblings = any(self.contract.family_for(p.rstrip("/") + "/") == family
                           for p in self.static)
            return "missing" if siblings else "unverifiable"
        return "missing" if self.static or self.dynamic else "unverifiable"


# -- checks -----------------------------------------------------------------

@dataclass
class Context:
    contract: object
    facts: Facts | None
    today: date
    view: live.View
    routes: Routes
    competitors: list[str]
    family: str | None = None
    urls: dict = field(default_factory=dict)  # resolved file path -> public or local URL


class Result:
    def __init__(self, check: str):
        self.check = check
        self.failed: list[tuple[int | None, str]] = []
        self.unread: list[tuple[int | None, str]] = []
        self.reason: str | None = None  # why nothing at all was checked

    @property
    def status(self) -> str:
        if self.failed:
            return "fail"
        return "not-checked" if self.unread or self.reason else "pass"


def _length(doc: Doc, name: str, result: Result) -> None:
    bounds = patterns.length_rules()[name]
    line, value = doc.meta.get(name, (1, ""))
    value = " ".join(value.split())
    if not value:
        result.failed.append((line, f"no {name} in the front matter or head"))
    elif not bounds["min"] <= len(value) <= bounds["max"]:
        result.failed.append((line, f"{name} has {len(value)} characters; the rules file allows "
                                    f"{bounds['min']} to {bounds['max']}"))


def _one_h1(doc: Doc, rendered: dict | None, result: Result) -> None:
    if len(doc.h1) == 1:
        return
    if not doc.h1 and rendered and rendered.get("status") == 200 and len(rendered.get("h1", [])) == 1:
        return  # the template renders it
    for line in doc.h1 or [1]:
        result.failed.append((line, f"{len(doc.h1)} top headings; a page has exactly one"))


def _external(ctx: Context, url: str) -> bool:
    """An http link that leaves the site."""
    try:
        return url.lower().startswith(("http://", "https://", "//")) and bool(
            urlsplit(url).hostname) and not ctx.view.is_site(url)
    except ValueError:
        return False


def _source_link(ctx: Context, links: list[str]) -> bool:
    return any(_external(ctx, u) and not ctx.view.policy.is_blocked(urlsplit(u).hostname)
               for u in links)


def _links(ctx: Context, doc: Doc, internal: Result, external: Result) -> None:
    declared = ctx.contract.data.get("policy", {}).get("no_fetch_file")
    url = ctx.urls.get(doc.path)
    for line, href in sorted(set(doc.links)):
        href = href.strip()
        try:
            parts = urlsplit(href)
            host = (parts.hostname or "").rstrip(".")
        except ValueError:
            internal.failed.append((line, f"not a readable link: {href}"))
            continue
        if host and ctx.view.policy.is_blocked(host):
            external.failed.append((line, f"{host} is on the project's no-fetch list"))
            continue
        if host and not ctx.view.is_site(href if parts.scheme else "https:" + href):
            continue
        if not host and (parts.scheme or not parts.path):
            continue  # mailto, tel, data, or an anchor on this page
        if re.search(r"[{}$]", href):
            internal.unread.append((line, f"built by code: {href}"))
            continue
        path = parts.path or "/"
        if not path.startswith("/"):
            if ctx.routes.file(doc.path.parent, path):
                continue
            if not url:
                if Path(path).suffix:
                    internal.failed.append((line, f"no file for the relative link {href}"))
                else:
                    internal.unread.append((line, f"relative page link {href}: pass --url-for"))
                continue
            path = urlsplit(urljoin(url, path)).path
        state = ctx.routes.state(path, doc.path)
        if state == "missing":
            internal.failed.append((line, f"no file or route for {href}"))
        elif state == "unverifiable":
            internal.unread.append((line, f"only a route pattern matches {href}; the page "
                                          "could not be confirmed"))
    if not declared:
        external.reason = "the contract declares no no-fetch list (policy.no_fetch_file)"


def _sentence(text: str, offset: int) -> str:
    start = 0
    for match in re.finditer(r"[.!?][\"')\]]?(?=\s|$)", text):
        if match.end() > offset:
            return text[start:match.end()]
        start = match.end()
    return text[start:]


def _units(doc: Doc) -> list[Unit]:
    meta = [Unit(line, value, [], "meta") for line, value in doc.meta.values() if value]
    return meta + doc.units


def confirmed_by(facts: Facts | None, sentence: str, *, heading: bool = False) -> str | None:
    """The id of the confirmed fact that states what the sentence claims."""
    if not facts:
        return None
    claimed = {n for _, n in patterns.numbers(sentence, heading=heading)}
    above = {s for _, s in patterns.superlatives(sentence)}
    said = patterns.words(sentence)
    for fact in facts.confirmed:
        known = patterns.words(fact.claim)
        if (claimed <= {n for _, n in patterns.numbers(fact.claim)}
                and above <= {s for _, s in patterns.superlatives(fact.claim)}
                and len(said & known) >= max(min(2, len(known)), (len(known) + 1) // 2)):
            return fact.id
    return None


def uses_unconfirmed(facts: Facts, sentence: str) -> str | None:
    """The id of the "To confirm" item the sentence states."""
    said, text = patterns.words(sentence), normalize(sentence)
    present = {n for _, n in patterns.numbers(sentence)}
    for item in facts.to_confirm:
        known = patterns.words(item.claim)
        counted = {n for _, n in patterns.numbers(item.claim)}
        shared = said & known
        if (normalize(item.claim) in text
                or (counted and counted <= present and shared)
                or (len(shared) >= 2 and len(shared) >= 0.75 * len(known))):
            return item.id
    return None


def _claims(ctx: Context, doc: Doc, claims: Result, unconfirmed: Result, competitor: Result) -> None:
    names = [re.compile(rf"(?<!\w){re.escape(n)}(?!\w)", re.IGNORECASE) for n in ctx.competitors]
    if ctx.facts is None:
        unconfirmed.reason = "no facts file to read"
    seen: set[tuple] = set()
    for unit in _units(doc):
        heading = unit.kind == "heading" or (unit.kind == "meta" and unit.line == doc.meta.get("title", (0,))[0])
        sourced = _source_link(ctx, unit.links)
        found = patterns.numbers(unit.text, heading=heading) + patterns.superlatives(unit.text)
        compared = [(m.start(), m[0]) for rule in [patterns.COMPARATIVE, *names]
                    for m in rule.finditer(unit.text)]
        every = [(m.start(), "") for m in re.finditer(r"\S[^.!?]*(?:[.!?]+(?!\s)[^.!?]*)*[.!?]*", unit.text)]
        for kind, offsets in (("to_confirm", every), ("claim", sorted(found)),
                              ("competitor", sorted(compared))):
            for offset, token in offsets:
                sentence = " ".join(_sentence(unit.text, offset).split())
                line = unit.line + unit.text.count("\n", 0, offset)
                if (kind, unit.line, sentence) in seen or not sentence:
                    continue
                matched = confirmed_by(ctx.facts, sentence, heading=heading)
                if kind == "to_confirm":
                    item = ctx.facts and not matched and uses_unconfirmed(ctx.facts, sentence)
                    if not item:
                        continue
                    unconfirmed.failed.append((line, f'uses "To confirm" item {item}: {sentence[:160]}'))
                elif matched or sourced:
                    continue
                elif kind == "claim":
                    claims.failed.append((line, f"no confirmed fact and no source link in the "
                                                f"paragraph ({token}): {sentence[:160]}"))
                else:
                    competitor.failed.append((line, f"comparison with others without a source: "
                                                    f"{sentence[:160]}"))
                seen.add((kind, unit.line, sentence))


def shared_check():
    """``geo.facts_fit`` when the engine has it, so the gate is never laxer than it."""
    try:
        return importlib.import_module("..geo.facts_fit", __package__)
    except ImportError:
        return None


def _shared_unconfirmed(ctx: Context, doc: Doc, result: Result) -> None:
    """Add the "To confirm" matches of the shared check that the reading above missed.

    Its claim findings are not taken: the claims check here is the one for the
    gate (it reads titles and descriptions and accepts no internal link).
    """
    module = shared_check()
    if module is None or ctx.facts is None:
        return
    known = {"confirmed": [f.claim for f in ctx.facts.confirmed],
             "to_confirm": [f.claim for f in ctx.facts.to_confirm]}
    # The text without code and comments, under the file's own name (md or html).
    for found in module.check(doc.visible, doc.path.name, known)["findings"]:
        at = re.search(r" line (\d+)$", found["evidence"])
        if found["id"] != "facts.to_confirm" or not at:
            continue
        line = int(at[1])
        ends = [u.line + u.text.count("\n") for u in doc.units if u.line <= line]
        if not any(line <= seen <= max(ends, default=line) for seen, _ in result.failed if seen):
            result.failed.append((line, found["message"]))


def _structured(doc: Doc, url: str | None, rendered: dict | None, result: Result) -> None:
    found = []
    readable = False
    if doc.path.suffix.lower() in (".html", ".htm"):
        if doc.scripts:
            readable = True
            found += [(doc.scripts[0][0], f) for f in structured_data.validate_html(doc.raw, doc.shown)]
    else:
        for line, script in doc.scripts:
            if not re.match(r"\s*(\[\s*)?\{\s*[\"}]", script):  # an expression, not JSON
                result.unread.append((line, "JSON-LD is built by code; pass --url-for to check the "
                                            "rendered page"))
                continue
            readable = True
            html = f'<script type="application/ld+json">{script}</script>'
            found += [(line, f) for f in structured_data.validate_html(html, doc.shown)]
    if url:
        if rendered.get("state") == "not_read" or rendered.get("status") != 200:
            why = rendered.get("reason") or f"HTTP {rendered.get('status')}"
            result.unread.append((None, f"the rendered page was not read ({why}): {url}"))
        elif rendered.get("jsonld") or rendered.get("jsonld_errors"):
            readable = True
            result.unread.clear()  # the rendered markup answers what the source could not
            found += [(None, f) for f in structured_data.validate_facts(rendered, url)]
    for line, finding in found:
        if finding["level"] == "required":
            result.failed.append((line, f"{finding['message']} ({finding['url']})"))
    if not readable and not result.unread:
        result.reason = "no JSON-LD in the file" + (" or in the rendered page" if url else "")


def check_file(ctx: Context, doc: Doc) -> dict:
    url = ctx.urls.get(doc.path)
    rendered = live.page_facts(url, ctx.view.policy, view=live.View(ctx.contract, url)) if url else None
    results = {name: Result(name) for name in CHECKS}
    _length(doc, "title", results["title"])
    _length(doc, "description", results["description"])
    _one_h1(doc, rendered, results["one_h1"])
    _links(ctx, doc, results["internal_links"], results["external_links"])
    _claims(ctx, doc, results["claims"], results["to_confirm"], results["competitor_claims"])
    _shared_unconfirmed(ctx, doc, results["to_confirm"])
    for stale in freshness.check_text(doc.path, doc.raw, today=ctx.today, shown=doc.shown):
        results["stale_year"].failed.append((stale.line, f"{stale.reason}: {stale.text}"))
    _structured(doc, url, rendered, results["structured_data"])
    visible = doc.visible.split("\n")
    for number, line in enumerate(visible, 1):
        for match in patterns.PLACEHOLDER.finditer(line):
            results["placeholders"].failed.append((number, f"placeholder left in the text: {match[0]}"))

    checks, findings = [], []
    for name, result in results.items():
        catalog = CATALOG.get(name)
        disabled = ctx.contract.disabled_checks.get(catalog)
        status = "not-checked" if disabled else result.status
        items = [] if disabled else ([("fail", "measured", *i) for i in result.failed]
                                     + [("warn", "not_read", *i) for i in result.unread])
        reason = f"disabled in the contract: {disabled}" if disabled else result.reason
        if not reason and status == "not-checked":
            reason = result.unread[0][1]
        checks.append({"check": name, "status": status,
                       "count": sum(1 for i in items if i[0] == "fail"),
                       "lines": sorted({i[2] for i in items if i[2]}), "reason": reason})
        for level, state, line, message in items:
            findings.append({
                "id": f"content.{name}", "catalog_id": catalog, "level": level, "state": state,
                "family": ctx.family, "line": line, "message": message,
                "evidence": f"{doc.shown}:{line}" if line else url or doc.shown})
    return {"file": doc.shown, "url": url, "checks": checks, "findings": findings,
            "patterns": patterns.listed([(u.line, u.text) for u in _units(doc)])}
