"""The content workflow and the facts file it works from.

The facts file has a "Confirmed" part (each claim with its source) and a "To
confirm" part. The only write the engine makes to it is an appended row under
"To confirm"; no code here can move a row to the confirmed part.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

from ..runstore import write_atomic

_HEADING = re.compile(rb"^##(?!#)[ \t]+(.*?)[ \t#]*\r?$", re.MULTILINE)
_BULLET = re.compile(r"^\s*[-*+]\s+(.*\S)\s*$")
_ROW = "| Claim | Where it was met | Date |"


class FactsError(Exception):
    """The facts file cannot be used or the write is refused."""


@dataclass
class Fact:
    id: str
    claim: str
    source: str  # for a "To confirm" item: where it was met
    date: str
    line: int


@dataclass
class Facts:
    path: Path | None
    confirmed: list[Fact] = field(default_factory=list)
    to_confirm: list[Fact] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)


def normalize(text: str) -> str:
    return " ".join(text.lower().split()).rstrip(".")


def fact_id(prefix: str, claim: str) -> str:
    """Stable under reordering: derived from the claim's own words."""
    return f"{prefix}-{hashlib.sha256(normalize(claim).encode()).hexdigest()[:8]}"


def _cells(line: str) -> list[str]:
    inner = line.strip().strip("|")
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", inner)]


def _section_name(title: str) -> str | None:
    title = normalize(title)
    return title if title in ("confirmed", "to confirm") else None


def parse(text: str, path: Path | None = None) -> Facts:
    facts = Facts(path)
    text = re.sub(r"<!--.*?-->", lambda m: re.sub(r"[^\n]", " ", m[0]), text, flags=re.DOTALL)
    section, header = None, None
    for number, line in enumerate(text.splitlines(), 1):
        heading = re.match(r"##(?!#)\s+(.*?)[\s#]*$", line)
        if heading:
            section, header = _section_name(heading[1]), None
            continue
        if section is None:
            continue
        row: dict[str, str] = {}
        if line.lstrip().startswith("|"):
            cells = _cells(line)
            if all(re.fullmatch(r":?-*:?", c) for c in cells):
                continue
            if header is None:
                header = [c.lower() for c in cells]
                continue
            row = dict(zip(header, cells))
            claim = row.get("claim") or next((c for c in cells if c), "")
        elif match := _BULLET.match(line):
            claim = match[1]
        else:
            continue
        if not claim:
            continue
        source = row.get("source") or row.get("where it was met") or ""
        confirmed = section == "confirmed"
        if confirmed and not source:
            facts.problems.append(f"line {number}: a claim without a source is not confirmed")
            continue
        item = Fact(row.get("id") or fact_id("F" if confirmed else "T", claim), claim, source,
                    row.get("date", ""), number)
        (facts.confirmed if confirmed else facts.to_confirm).append(item)
    return facts


def facts_path(contract) -> Path:
    path = contract.role_path("facts")
    if path is None:
        raise FactsError("the contract maps no paths.facts")
    if not path.is_file():
        raise FactsError(f"the facts file does not exist: {path}")
    return path


def load(contract) -> Facts:
    path = facts_path(contract)
    return parse(path.read_text(encoding="utf-8-sig", errors="replace"), path)


def _cell(text: str) -> str:
    """One table cell: one line, no pipe breaks, no comment that hides what follows."""
    text = " ".join(text.split()).replace("<!--", "< !--").replace("-->", "-- >")
    return re.sub(r"(?<!\\)\|", r"\\|", text)


def add_to_confirm(contract, text: str, where: str, today: str) -> tuple[Fact, bool]:
    """Append one row under "To confirm": (item, added). Nothing else changes."""
    claim, place = _cell(text), _cell(where)
    if not claim or not place:
        raise FactsError("both --text and --where must say something")
    path = facts_path(contract).resolve()
    raw = path.read_bytes()
    before = parse(raw.decode("utf-8-sig", errors="replace"), path)
    wanted = normalize(claim.replace("\\|", "|"))
    for item in before.confirmed:
        if normalize(item.claim) == wanted:
            raise FactsError(f"already confirmed as {item.id}; nothing was written")
    for item in before.to_confirm:
        if normalize(item.claim) == wanted:
            return item, False
    newline = b"\r\n" if b"\r\n" in raw else b"\n"
    headings = list(_HEADING.finditer(raw))
    index = next((i for i, m in enumerate(headings)
                  if _section_name(m[1].decode("utf-8", "replace")) == "to confirm"), None)
    row = f"| {claim} | {place} | {today} |".encode()
    if index is None:
        head = raw + (b"" if not raw or raw.endswith(b"\n") else newline)
        table = [b"", b"## To confirm", b"", b"Nothing listed here is used in a page or stated as fact.",
                 b"", _ROW.encode(), b"|---|---|---|", row, b""]
        updated = head + newline.join(table)
    else:
        start = headings[index].end()
        end = headings[index + 1].start() if index + 1 < len(headings) else len(raw)
        lines = raw[start:end].splitlines(keepends=True)
        rows = [i for i, line in enumerate(lines) if line.lstrip().startswith(b"|")]
        if rows:
            at, new = rows[-1] + 1, [row + newline]
        else:
            at = len(lines)
            while at and not lines[at - 1].strip():
                at -= 1
            new = [newline, _ROW.encode() + newline, b"|---|---|---|" + newline, row + newline]
        if at and not lines[at - 1].endswith((b"\n", b"\r")):
            lines[at - 1] += newline
        lines[at:at] = new
        updated = raw[:start] + b"".join(lines) + raw[end:]
    after = parse(updated.decode("utf-8-sig", errors="replace"), path)
    if [(f.claim, f.source) for f in after.confirmed] != [(f.claim, f.source) for f in before.confirmed] \
            or len(after.to_confirm) != len(before.to_confirm) + 1:
        raise FactsError("the facts file has a layout this command cannot append to safely; "
                         "nothing was written")
    write_atomic(path, updated)
    return after.to_confirm[-1], True
