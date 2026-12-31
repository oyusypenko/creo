"""The issue catalog: parse, validate, select and index the entry files.

One entry is one file in reference/catalog/<ID>.md with flat front matter and
eight fixed sections (plugins/creo-seo/docs/ISSUE-CATALOG.md section 1). INDEX.md and
index.json are generated from the entries and never edited by hand.
"""

from __future__ import annotations

import calendar
import json
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from . import minischema
from .contract import CAPABILITIES, Contract
from .minischema import Problem

CATALOG_DIR = Path(__file__).resolve().parents[2] / "reference" / "catalog"
SECTIONS = ("Symptom", "Check", "Causes", "Confirm", "Handling", "Do not", "Verdict", "Evidence")
STAGES = ("prelaunch", "launch", "growth", "recovery")
# Port names of PROJECT-CONTRACT section 5.
PORTS = ("family_counts", "index_policy", "live_check", "outcomes", "crawler_summary",
         "assistant_usage", "changed_urls")
# A port that answers the same question as a capability, and the other way round.
_SAME_QUESTION = {"crawler_logs": "crawler_summary", "crawler_summary": "crawler_logs"}
MAX_LINES = 200  # a file must be under this
STALE_MONTHS = 6
ENTRY_NAME = re.compile(r"^[A-Z]{3}-\d{2}$")


@dataclass
class Entry:
    id: str
    title: str
    cls: str
    modules: list[str]
    stages: list[str]
    needs: list[str]
    check_kind: str
    seen_on: int
    status: str
    last_verified: str
    checked_on: str | None = None
    sections: dict[str, str] = field(default_factory=dict)
    path: Path | None = None

    def front(self) -> dict:
        data = {"id": self.id, "title": self.title, "class": self.cls, "modules": self.modules,
                "stages": self.stages, "needs": self.needs, "check_kind": self.check_kind,
                "seen_on": self.seen_on, "status": self.status,
                "last_verified": self.last_verified}
        if self.checked_on:
            data["checked_on"] = self.checked_on
        return data


def split_front_matter(text: str) -> tuple[dict, str]:
    """Flat "key: value" front matter; "[a, b]" is a list. Raises ValueError."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError("the file does not start with front matter (---)")
    data: dict = {}
    for number, line in enumerate(lines[1:], start=2):
        if line.strip() == "---":
            return data, "\n".join(lines[number:])
        if not line.strip():
            continue
        key, colon, value = line.partition(":")
        key, value = key.strip(), value.strip()
        if not colon or not key:
            raise ValueError(f"front matter line {number} is not 'key: value'")
        if key in data:
            raise ValueError(f"front matter repeats the key {key}")
        if value.startswith("[") and value.endswith("]"):
            data[key] = [item.strip() for item in value[1:-1].split(",") if item.strip()]
        elif re.fullmatch(r"-?\d+", value):
            data[key] = int(value)
        else:
            data[key] = value
    raise ValueError("front matter is not closed with ---")


def split_sections(body: str) -> list[tuple[str, str]]:
    """(heading, text) for every "## " heading, in file order."""
    parts = re.split(r"(?m)^## +(.+?)\s*$", body)
    return [(parts[i], parts[i + 1].strip()) for i in range(1, len(parts), 2)]


def parse(path: Path) -> tuple[Entry | None, list[Problem]]:
    """One entry and every problem with it; no entry when it cannot be read."""
    name = path.name
    try:
        text = path.read_text(encoding="utf-8")
        front, body = split_front_matter(text)
    except (OSError, ValueError) as exc:
        return None, [Problem(name, str(exc))]
    problems = [Problem(f"{name}: {p.path}", p.message, p.level)
                for p in minischema.validate(front, minischema.load_schema("catalog-entry"))]
    if minischema.errors(problems):
        return None, problems
    if front["id"] != path.stem:
        problems.append(Problem(f"{name}: id", "the id does not equal the file name"))
    sections = split_sections(body)
    found = tuple(title for title, _ in sections)
    if found != SECTIONS:
        problems.append(Problem(f"{name}: sections",
                                f"expected the headings {', '.join(SECTIONS)} in this order"))
    problems += [Problem(f"{name}: {title}", "the section is empty")
                 for title, content in sections if not content]
    known = set(CAPABILITIES) | set(PORTS)
    problems += [Problem(f"{name}: needs", f"{need} is not a capability or port of the contract")
                 for need in front["needs"] if need not in known]
    count = len(text.splitlines())
    if count >= MAX_LINES:
        problems.append(Problem(name, f"{count} lines; a catalog file stays under {MAX_LINES}"))
    entry = Entry(
        id=front["id"], title=front["title"], cls=front["class"], modules=front["modules"],
        stages=front["stages"], needs=front["needs"], check_kind=front["check_kind"],
        seen_on=front["seen_on"], status=front["status"], last_verified=front["last_verified"],
        checked_on=front.get("checked_on"), sections=dict(sections), path=path)
    return entry, problems


def entry_files(directory: Path = CATALOG_DIR) -> list[Path]:
    return sorted(p for p in directory.glob("*.md") if ENTRY_NAME.match(p.stem))


def load(directory: Path = CATALOG_DIR) -> tuple[list[Entry], list[Problem]]:
    entries, problems = [], []
    for path in entry_files(directory):
        entry, found = parse(path)
        problems += found
        if entry:
            entries.append(entry)
    return entries, problems


def validate(directory: Path = CATALOG_DIR) -> list[Problem]:
    """Every entry problem, plus the line limit on every other Markdown file."""
    problems = load(directory)[1]
    for path in sorted(directory.glob("*.md")):
        if not ENTRY_NAME.match(path.stem):
            count = len(path.read_text(encoding="utf-8").splitlines())
            if count >= MAX_LINES:
                problems.append(Problem(path.name,
                                        f"{count} lines; a catalog file stays under {MAX_LINES}"))
    return problems


def declared(contract: Contract, need: str) -> bool:
    """True when the contract provides the capability or port."""
    for name in (need, _SAME_QUESTION.get(need)):
        if name is None:
            continue
        if contract.adapter(name):
            return True
        source = contract.source(name)
        if name == "algorithm_updates":
            return (source or {}).get("access") != "none"
        if source and source.get("access", "none") != "none":
            return True
    return need == "outcomes" and bool(contract.stats)


def applicable(resolved, entries: list[Entry] | None = None) -> list[dict]:
    """Entries that run on this site, each marked ready, "needs X" or manual.

    Rule: every module of the entry is switched on (or it names none), the site
    stage is one of its stages, it is not retired and the contract does not
    disable it. A missing capability is reported before "manual".
    """
    contract = resolved.contract
    out = []
    for entry in load()[0] if entries is None else entries:
        if (entry.status != "active" or entry.id in contract.disabled_checks
                or contract.stage not in entry.stages
                or not set(entry.modules) <= contract.modules):
            continue
        missing = [n for n in entry.needs if not declared(contract, n)]
        if missing:
            mark = "needs " + ", ".join(missing)
        else:
            mark = "manual" if entry.check_kind == "manual" else "ready"
        out.append({"id": entry.id, "title": entry.title, "class": entry.cls,
                    "check_kind": entry.check_kind, "mark": mark})
    return out


def add_months(day: date, months: int) -> date:
    year, month = divmod(day.month - 1 + months, 12)
    year += day.year
    month += 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def stale(today: date, entries: list[Entry] | None = None) -> list[Entry]:
    """Active entries whose last verification is more than six months old."""
    return [e for e in (load()[0] if entries is None else entries)
            if e.status == "active"
            and add_months(date.fromisoformat(e.last_verified), STALE_MONTHS) < today]


def build_index(entries: list[Entry]) -> tuple[str, str]:
    """(INDEX.md, index.json) for these entries; same input, same bytes."""
    entries = sorted(entries, key=lambda e: e.id)
    lines = ["# Issue catalog index", "",
             "Generated by `creo_seo.py catalog index --write`. Do not edit.",
             f"Entries: {len(entries)}. A retired entry is marked (retired).", "",
             "## By class"]
    for cls in sorted({e.cls for e in entries}):
        lines += ["", f"### {cls}", ""]
        lines += [f"- {e.id} {e.title}{' (retired)' if e.status == 'retired' else ''}"
                  for e in entries if e.cls == cls]
    lines += ["", "## By module", ""]
    names = sorted({m for e in entries for m in e.modules})
    for name, picked in [("every site", [e for e in entries if not e.modules])] + [
            (m, [e for e in entries if m in e.modules]) for m in names]:
        lines.append(f"- {name}: {', '.join(e.id for e in picked)}")
    lines += ["", "## By stage", ""]
    for stage in STAGES:
        lines.append(f"- {stage}: {', '.join(e.id for e in entries if stage in e.stages)}")
    data = [{**e.front(), "file": f"{e.id}.md"} for e in entries]
    return "\n".join(lines) + "\n", json.dumps({"entries": data}, indent=1) + "\n"


def index_differences(directory: Path = CATALOG_DIR) -> list[str]:
    """Names of generated files that do not match the entries."""
    markdown, data = build_index(load(directory)[0])
    out = []
    for name, wanted in (("INDEX.md", markdown), ("index.json", data)):
        path = directory / name
        if not path.is_file() or path.read_text(encoding="utf-8") != wanted:
            out.append(name)
    return out


def write_index(directory: Path = CATALOG_DIR) -> list[Path]:
    markdown, data = build_index(load(directory)[0])
    paths = [directory / "INDEX.md", directory / "index.json"]
    paths[0].write_text(markdown, encoding="utf-8")
    paths[1].write_text(data, encoding="utf-8")
    return paths
