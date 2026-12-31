"""Text patterns of the content gate: claims, placeholders and listed phrases."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

REFERENCE = Path(__file__).resolve().parents[3] / "reference" / "content"

_ISO_DATE = r"\b\d{4}-\d{2}-\d{2}\b"
_NUMBER = re.compile(
    _ISO_DATE + r"|(?<![\w.,/-])(?:[$\u20ac\u00a3]\s?)?\d+(?:[.,]\d+)*(?!D\b)"
    r"(?:\s?(?:%|percent\b|x\b|k\b|bn\b|million\b|billion\b|thousand\b))?", re.IGNORECASE)
_WORD_NUMBER = re.compile(
    r"\b(twice|double[sd]?|triple[sd]?|half of|hundreds of|thousands of|millions of|billions of)\b",
    re.IGNORECASE)
_LABEL = re.compile(r"\b(step|chapter|figure|table|section|part|question|no\.)\s*$", re.IGNORECASE)
_SUPERLATIVE = re.compile(
    r"\b(best(?![- ](?:practices?|before)\b)|fastest|cheapest|largest|biggest|smallest|easiest|"
    r"highest|lowest|strongest|safest|newest|simplest|lightest|longest|leading|world[- ]class|"
    r"unrivall?ed|unmatched|top-rated|guaranteed|no\.\s?1(?!\d)|number one|the only|the first ever|the most \w+|"
    r"most (?:popular|accurate|advanced|trusted|used|complete|reliable|affordable|powerful))\b|#1\b",
    re.IGNORECASE)
COMPARATIVE = re.compile(
    r"\b(competitors?|competing (?:tools?|products?|services?|sites?)|(?:unlike|than) (?:any )?other\b|"
    r"other (?:tools|providers|vendors|apps|services|platforms|products|sites) |"
    r"alternatives? to|compared (?:to|with)|versus|vs\.)", re.IGNORECASE)
PLACEHOLDER = re.compile(
    r"(?i:lorem ipsum)|\bTODO\b|\bTBD\b|\bFIXME\b|\bTK\b|\bXXX\b|<[^<>\n]*(?i:from source)[^<>\n]*>|"
    r"\{\{[^{}\n]*\}\}|\[(?i:insert|add|your)\b[^\]\n]*\](?!\()")
_STOP = frozenset(
    "the a an and or of to in on at for with from by is are was were be been it its this that these "
    "those as per our your their we you they he she has have had can may will would not no all any "
    "more most than into over under about also just only one two there here".split())


def words(text: str) -> set[str]:
    """Content words, with a plural s removed."""
    found = re.findall(r"[^\W\d_]{3,}", text.lower())
    return {w[:-1] if len(w) > 3 and w.endswith("s") else w for w in found if w not in _STOP}


def _canonical(token: str) -> str:
    return re.sub(r"[\s,]", "", token.lower()).replace("percent", "%").rstrip(".")


def numbers(text: str, *, heading: bool = False) -> list[tuple[int, str]]:
    """(offset, canonical token) of every numeric or date claim in the text.

    A step or chapter label is not a claim. A bare year in a title or heading
    is left to the stale-year check.
    """
    out = []
    for match in _NUMBER.finditer(text):
        token = _canonical(match[0])
        if _LABEL.search(text[:match.start()]):
            continue
        if heading and re.fullmatch(r"20\d\d", token):
            continue
        out.append((match.start(), token))
    out += [(m.start(), m[0].lower()) for m in _WORD_NUMBER.finditer(text)]
    return sorted(out)


def superlatives(text: str) -> list[tuple[int, str]]:
    return [(m.start(), m[0].lower()) for m in _SUPERLATIVE.finditer(text)]


@lru_cache(maxsize=1)
def phrase_rules() -> list[tuple[str, re.Pattern]]:
    data = json.loads((REFERENCE / "ai-patterns.json").read_text(encoding="utf-8"))
    return [(category, re.compile(rf"(?<!\w)(?:{pattern})(?!\w)", re.IGNORECASE))
            for category, items in data["categories"].items() for pattern in items]


def listed(units: list[tuple[int, str]]) -> dict:
    """Machine-sounding phrases with their lines and a count per category."""
    items, counts = [], {}
    for start, text in units:
        flat = text.replace("\u2019", "'")
        for category, rule in phrase_rules():
            for match in rule.finditer(flat):
                items.append({"category": category, "phrase": match[0].lower(),
                              "line": start + flat.count("\n", 0, match.start())})
                counts[category] = counts.get(category, 0) + 1
    return {"counts": counts, "items": sorted(items, key=lambda i: (i["line"], i["phrase"]))}


@lru_cache(maxsize=1)
def length_rules() -> dict:
    """The bounds in the json block of gate-rules.md, the one place they are set."""
    text = (REFERENCE / "gate-rules.md").read_text(encoding="utf-8")
    return json.loads(re.search(r"```json\n(.*?)\n```", text, re.DOTALL)[1])
