"""Content fit against the facts file.

A claim with a number or a superlative must match a confirmed entry of the facts
file or carry a link to an external host. "most" is a superlative only before an
adjective or adverb, told by its ending or a short list: a heuristic. Anything matching a "To confirm" item is an error.
The match is by shared words and numbers, not by meaning: a finding is a reason
to look, and a pass is not proof that a claim is true.
"""

from __future__ import annotations

import re

from . import finding
from .integrity import read_document

_NUMBER = re.compile(r"(?<![\w.])\d+(?:[.,]\d+)*")
_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b|\b(?:19|20)\d{2}\b")
# Words after "most" that make it a superlative: adjective and adverb endings, and
# common adjectives the endings miss. Plural nouns end in s and do not match.
_GRADED = (r"(?:(?!(?:family|supply|assembly|equipment|clothing|material|metal|management|"
           r"content|payment|shipment|animal|hospital|table|cable|vegetable)\b)"
           r"[a-z]{2,}(?:able|ible|ful|ive|ous|ic|ical|al|ed|ly|ing|ant|ent|ate|ar)|"
           r"popular|common|trusted|secure|simple|modern|compact|robust|complete|advanced|"
           r"recent|versatile|efficient|sturdy|easy|healthy|trustworthy|cost-effective|"
           r"up-to-date|in-depth|sought-after)\b")
_SUPERLATIVE = re.compile(
    r"#\s?1\b|\bno\.\s?1\b|\bnumber one\b|\b(?:best|fastest|cheapest|largest|biggest|leading|"
    r"top-rated|the only|the first|highest|lowest|easiest|unmatched|unrivalled|"
    r"guaranteed)\b|\bmost[ -]" + _GRADED, re.I)
_STOP = frozenset("a an and are as at be by for from has have in is it its of on or our that the "
                  "their this to was we were will with you your number count total".split())
_CONFIRMED_SHARE = 0.5
_TO_CONFIRM_SHARE = 0.6


def _words(text: str) -> set[str]:
    found = re.findall(r"[^\W\d_]{2,}", text.lower())
    return {w.rstrip("s") if len(w) > 3 else w for w in found if w not in _STOP}


def _numbers(text: str) -> set[str]:
    return {n.replace(",", "") for n in _NUMBER.findall(_DATE.sub(" ", text))}


def parse_facts(text: str) -> dict[str, list[str]]:
    """{"confirmed": [claim], "to_confirm": [claim]} from the two parts of the facts file."""
    out: dict[str, list[str]] = {"confirmed": [], "to_confirm": []}
    part = None
    column = 0
    header_seen = False
    for line in text.splitlines():
        line = line.strip()
        heading = re.match(r"#{1,6}\s+(.*)", line)
        if heading:
            name = heading.group(1).lower()
            part = "to_confirm" if name.startswith("to confirm") else (
                "confirmed" if name.startswith("confirmed") else None)
            header_seen = False
            continue
        if part is None:
            continue
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if all(re.fullmatch(r":?-+:?", c or "-") for c in cells):
                continue
            if not header_seen:
                header_seen = True
                names = [c.lower() for c in cells]
                column = names.index("claim") if "claim" in names else 0
                continue
            if column < len(cells) and cells[column]:
                out[part].append(cells[column])
        elif re.match(r"[-*+]\s+", line):
            out[part].append(re.sub(r"^[-*+]\s+", "", line))
    return out


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]


def _is_confirmed(sentence: str, confirmed: list[str]) -> bool:
    words, numbers = _words(sentence), _numbers(sentence)
    superlatives = {m.lower() for m in _SUPERLATIVE.findall(sentence)}
    for claim in confirmed:
        theirs = _words(claim)
        if not theirs or len(words & theirs) / len(theirs) < _CONFIRMED_SHARE:
            continue
        if numbers <= _numbers(claim) and all(s in claim.lower() for s in superlatives):
            return True
    return False


def _unconfirmed_match(sentence: str, to_confirm: list[str], has_signal: bool) -> str | None:
    words = _words(sentence)
    for claim in to_confirm:
        theirs = _words(claim)
        if not theirs:
            continue
        shared = len(words & theirs)
        needed = _TO_CONFIRM_SHARE if has_signal else 1.0
        if shared >= min(2, len(theirs)) and shared / len(theirs) >= needed:
            return claim
    return None


def check(text: str, where: str, facts: dict[str, list[str]], family: str | None = None,
          hosts=()) -> dict:
    """{"claims": count checked, "findings": [...]} for one content file or page."""
    page = read_document(text, where, hosts)
    findings, claims = [], 0
    for block in page.claim_blocks:
        for sentence in _sentences(block.claim_text):
            signal = bool(_numbers(sentence) or _SUPERLATIVE.search(sentence))
            claims += signal
            evidence = f"{where} line {block.line}"
            pending = _unconfirmed_match(sentence, facts["to_confirm"], signal)
            if pending:
                findings.append(finding(
                    "facts.to_confirm", "fail",
                    f"states a claim listed under To confirm ({pending}): {sentence[:160]}",
                    evidence, catalog_id="CNT-05", family=family))
            elif signal and not block.has_link and not _is_confirmed(sentence, facts["confirmed"]):
                findings.append(finding(
                    "facts.unsupported_claim", "fail",
                    f"claim with a number or superlative has no confirmed fact and no source "
                    f"link: {sentence[:160]}", evidence, catalog_id="CNT-05", family=family))
    return {"claims": claims, "findings": findings}
