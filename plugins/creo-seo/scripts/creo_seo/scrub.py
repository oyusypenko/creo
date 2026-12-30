"""Reject text that would carry product details out of a project.

A lesson may not name the site, its hosts, its families or its files, may not
hold an address, a link outside documentation hosts, an identifying figure or
anything shaped like a credential (plugins/creo-seo/docs/ISSUE-CATALOG.md section 3).
Person names cannot be detected by a script; the owner's review covers them.
"""

from __future__ import annotations

import re
import shlex
from dataclasses import dataclass
from urllib.parse import urlsplit

from .contract import Contract

DOCUMENTATION_HOSTS = frozenset("""
developers.google.com support.google.com status.search.google.com search.google.com
developers.bing.com www.bing.com blogs.bing.com developer.mozilla.org web.dev
www.rfc-editor.org www.w3.org schema.org sitemaps.org www.sitemaps.org www.indexnow.org
developers.cloudflare.com developers.openai.com platform.openai.com docs.anthropic.com
support.claude.com support.anthropic.com code.claude.com docs.perplexity.ai arxiv.org
""".split())
LIMIT = 20
_SECOND_LEVEL = frozenset(("co", "com", "net", "org", "gov", "ac", "edu"))
_STATUS_CODES = frozenset((200, 201, 204, 301, 302, 303, 304, 307, 308, 400, 401, 403, 404,
                           410, 429, 500, 502, 503, 504))

_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_URL = re.compile(r"(?i)\b(?:[a-z][a-z0-9+.-]*://|www\.)[^\s<>()\[\]\"'`]+")
_CREDENTIAL = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|\b(?:sk|pk|rk)[-_][A-Za-z0-9_-]{16,}"
    r"|\bAIza[A-Za-z0-9_-]{30,}"
    r"|\bgh[pousr]_[A-Za-z0-9]{20,}"
    r"|\bxox[abprs]-[A-Za-z0-9-]{10,}"
    r"|\bAKIA[0-9A-Z]{16}\b"
    r"|\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]+"
    r"|(?i:\b(?:api[-_]?key|token|secret|password)\s*[=:]\s*)[^\s'\"]{8,}"
    r"|\b(?=[A-Za-z0-9]*[0-9])(?=[A-Za-z0-9]*[a-z])(?=[A-Za-z0-9]*[A-Z])[A-Za-z0-9]{32,}\b")
_MONTH = (r"(?:January|February|March|April|May|June|July|August|September|October|"
          r"November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)\b\.?")
# Removed before figures are read: dates, identifiers, percentages and ratios.
_NOT_A_FIGURE = (
    re.compile(r"\b\d{4}-\d{2}-\d{2}\b"),
    re.compile(rf"(?i)\b\d{{1,2}}(?:st|nd|rd|th)? +{_MONTH}"),
    re.compile(rf"(?i)\b{_MONTH} +\d{{1,2}}(?:st|nd|rd|th)?\b"),
    re.compile(r"\b[A-Z]{1,5}-\d+(?:-\d+)*\b"),
    re.compile(r"\bC[0-4]\b"),
    re.compile(r"\b\d+(?:\.\d+)*\s*(?:%|percent\b|percentage points?\b)"),
    re.compile(r"\b\d+(?:\.\d+)?\s*(?::\s*\d+(?:\.\d+)?\b|x\b|times\b)"),
    re.compile(r"\b(?:RFC|rfc) ?\d+\b"),
    re.compile(r"(?i)\b(?:HTTP|status(?: code)?)[ :]+[1-5]\d\d\b"),
)
_FIGURE = re.compile(
    r"(?<![A-Za-z0-9_.])(\d{1,3}(?:[, ]\d{3})+|\d+)(\.\d+)?"
    r"(?:\s?(k|K|M|bn|thousand|million|billion)\b)?")
_SCALE = {"k": 1e3, "thousand": 1e3, "m": 1e6, "million": 1e6, "bn": 1e9, "billion": 1e9}


@dataclass(frozen=True)
class Finding:
    rule: str
    text: str
    line: int

    def __str__(self) -> str:
        return f"line {self.line}: {self.rule}: {self.text}"


def registrable_domain(host: str) -> str | None:
    """The last two labels, or three under a second-level suffix such as co.uk."""
    labels = host.lower().lstrip("*.").split(".")
    if len(labels) < 2 or all(label.isdigit() for label in labels):
        return None
    size = 3 if len(labels) > 2 and len(labels[-1]) == 2 and labels[-2] in _SECOND_LEVEL else 2
    return ".".join(labels[-size:])


def _word(term: str) -> re.Pattern:
    """The term where it is not part of a longer word."""
    left = r"(?<![A-Za-z0-9])" if term[:1].isalnum() else ""
    right = r"(?![A-Za-z0-9])" if term[-1:].isalnum() else ""
    return re.compile(left + re.escape(term) + right, re.IGNORECASE)


def _segments(pattern: str) -> set[str]:
    """Literal path words of a family pattern that are longer than three letters."""
    text = re.sub(r"\(\?P<\w+>|\\[A-Za-z]|\[[^\]]*\]|\{[^}]*\}", " ", pattern)
    return {word for word in re.findall(r"[A-Za-z][A-Za-z0-9_-]*", text)
            if sum(c.isalpha() for c in word) > 3}


def _mapped_paths(contract: Contract) -> set[str]:
    out: set[str] = set()
    for value in contract.data.get("paths", {}).values():
        out.update([value] if isinstance(value, str) else value)
    no_fetch = contract.data.get("policy", {}).get("no_fetch_file")
    if no_fetch:
        out.add(no_fetch)
    commands = list(contract.data.get("adapters", {}).values())
    commands += [v for k, v in contract.repo.get("commands", {}).items() if k != "local_url"]
    for command in commands:
        try:
            words = shlex.split(command)
        except ValueError:
            words = command.split()
        out.update(w for w in words if "/" in w and "://" not in w and not w.startswith("-"))
    out.add(str(contract.root))
    return {p.removeprefix("./").rstrip("/") for p in out if len(p.strip("./")) > 1}


def _terms(contract: Contract) -> list[tuple[str, re.Pattern]]:
    """(rule, pattern) for every product word of the contract."""
    out: list[tuple[str, str]] = []
    name = contract.name.strip()
    for variant in {name, name.replace("-", " "), name.replace(" ", "-")}:
        out.append(("site-name", variant))
    hosts = [h.lstrip("*.") for h in contract.hosts]
    hosts.append(urlsplit(contract.url).hostname or "")
    for host in hosts:
        out += [("host", host), ("domain", registrable_domain(host) or "")]
    out.append(("site-url", contract.url.rstrip("/")))
    for family in contract.families:
        out.append(("family-id", family.id))
        if family.pattern:
            out.append(("family-pattern", family.pattern))
            out += [("family-path-segment", w) for w in _segments(family.pattern)]
    out += [("mapped-path", path) for path in _mapped_paths(contract)]
    unique: dict[str, str] = {}
    for rule, term in out:
        if term:
            unique.setdefault(term.lower(), rule)
    return [(rule, _word(term)) for term, rule in unique.items()]


def _figures(line: str) -> list[str]:
    for pattern in _NOT_A_FIGURE:
        line = pattern.sub(" ", line)
    out = []
    for match in _FIGURE.finditer(line):
        whole, fraction, unit = match.groups()
        digits = re.sub(r"\D", "", whole)
        number = float(digits + (fraction or "")) * _SCALE.get((unit or "").lower(), 1)
        year = not fraction and not unit and whole == digits and len(digits) == 4 \
            and 1990 <= int(digits) <= 2099
        if number > LIMIT and not year:
            out.append(match[0])
    return out


def _is_documentation(url: str) -> bool:
    parts = urlsplit(url if "://" in url else "https://" + url)
    return (parts.hostname or "") in DOCUMENTATION_HOSTS and "@" not in parts.netloc


def scrub(text: str, contract: Contract) -> list[Finding]:
    """Every product detail found in the text, in line order."""
    terms = _terms(contract)
    out: list[Finding] = []
    for number, line in enumerate(text.splitlines(), start=1):
        def add(rule: str, found: str) -> None:
            finding = Finding(rule, found, number)
            if finding not in out:
                out.append(finding)

        for match in _CREDENTIAL.finditer(line):
            add("credential", match[0][:4] + "... (not shown)")
        line = _CREDENTIAL.sub(" ", line)
        for rule, pattern in terms:
            for match in pattern.finditer(line):
                add(rule, match[0])
        for match in _EMAIL.finditer(line):
            add("email", match[0])
        rest = _EMAIL.sub(" ", line)
        for match in _URL.finditer(rest):
            url = match[0].rstrip(".,;:!?")
            if not _is_documentation(url):
                add("url", url)
        for found in _figures(_URL.sub(" ", rest)):
            add("figure", found)
    return out
