"""The lessons outbox of a project: write a draft, validate and scrub it.

Lesson files live in the contract's `upstream_outbox` folder. Nothing here
writes into the engine's repository, commits or sends anything: promotion into
the catalog is a human step.
"""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path

from . import catalog, minischema, scrub
from .contract import Contract
from .minischema import Problem

TEMPLATE = Path(__file__).resolve().parents[2] / "templates" / "upstream" / "lesson.md"
BODY = (("symptom", "Symptom"), ("tried", "What was tried"), ("result", "Result"),
        ("proposed", "Proposed catalog text"))
TODO = "TODO"
HUMAN_STEP = ("Promotion into the catalog is a human step: review the file and carry it to the "
              "engine yourself. Nothing was sent or committed.")


class LessonError(Exception):
    """A lesson cannot be written or found; exit_code says why."""

    def __init__(self, message: str, exit_code: int = 2):
        super().__init__(message)
        self.exit_code = exit_code


def outbox(contract: Contract) -> Path:
    """The project's outbox folder; unavailable when the contract maps none."""
    path = contract.role_path("upstream_outbox")
    if path is None:
        raise LessonError("the contract maps no paths.upstream_outbox, so this project keeps "
                          "no lessons", 3)
    return path


def files(contract: Contract) -> list[Path]:
    folder = outbox(contract)
    return sorted(p for p in folder.glob("*.md") if p.name != "README.md") if folder.is_dir() else []


def new(contract: Contract, *, today: str, catalog_id: str = "new", cls: str | None = None,
        modules: list[str] | None = None, stage: str | None = None,
        evidence: str = "check", change_ids: list[str] | None = None,
        kind: str | None = None, symptom: str = "", tried: str = "", result: str = "",
        proposed: str = "") -> Path:
    """Write a draft. A section left empty holds TODO and fails `lessons check`."""
    folder = outbox(contract)
    if catalog_id != "new":
        entry = next((e for e in catalog.load()[0] if e.id == catalog_id), None)
        if entry is None:
            raise LessonError(f"{catalog_id} is not a catalog entry; use 'new' for a new one")
        cls = cls or entry.cls
        modules = entry.modules if modules is None else modules
    if not cls:
        raise LessonError("--class is required for a new entry")
    date.fromisoformat(today)
    values = {
        "KIND": kind or ("new_entry" if catalog_id == "new" else "entry_change"),
        "CATALOG_ID": catalog_id, "CLASS": cls, "MODULES": ", ".join(modules or []),
        "STAGE": stage or contract.stage, "EVIDENCE": evidence,
        "CHANGE_IDS": ", ".join(change_ids or []), "DATE": today,
        "SYMPTOM": symptom.strip() or TODO, "TRIED": tried.strip() or TODO,
        "RESULT": result.strip() or TODO, "PROPOSED": proposed.strip() or TODO,
    }
    text = re.sub(r"\{\{(\w+)\}\}", lambda m: values[m[1]], TEMPLATE.read_text(encoding="utf-8"))
    front, _ = catalog.split_front_matter(text)
    wrong = minischema.errors(minischema.validate(front, minischema.load_schema("lesson")))
    if wrong:
        raise LessonError("; ".join(f"{p.path}: {p.message}" for p in wrong))
    folder.mkdir(parents=True, exist_ok=True)
    number = 1
    while True:
        path = folder / f"{today}-{catalog_id}-{number}.md"
        try:
            with path.open("x", encoding="utf-8") as handle:
                handle.write(text)
            return path
        except FileExistsError:
            number += 1


def validate(text: str) -> list[Problem]:
    """Format rules: the front matter, a known catalog id and four filled sections."""
    try:
        front, body = catalog.split_front_matter(text)
    except ValueError as exc:
        return [Problem("front matter", str(exc))]
    out = minischema.errors(minischema.validate(front, minischema.load_schema("lesson")))
    wanted = front.get("catalog_id")
    known = {p.stem for p in catalog.entry_files()}
    if isinstance(wanted, str) and wanted != "new" and wanted not in known:
        out.append(Problem("catalog_id", f"{wanted} is not a catalog entry"))
    sections = dict(catalog.split_sections(body))
    for _, title in BODY:
        content = sections.get(title, "")
        if not content or content == TODO:
            out.append(Problem(title, "the section is missing or not written yet"))
    return out


def check(contract: Contract, path: Path | None = None) -> list[dict]:
    """Validate and scrub one lesson, or every lesson of the outbox."""
    if path is not None and not path.is_file():
        raise LessonError(f"no such lesson file: {path}")
    out = []
    for item in [path] if path else files(contract):
        try:
            text = item.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            out.append({"file": str(item), "problems": [f"cannot be read: {exc}"], "findings": []})
            continue
        out.append({
            "file": str(item),
            "problems": [f"{p.path}: {p.message}" for p in validate(text)],
            "findings": [{"rule": f.rule, "text": f.text, "line": f.line}
                         for f in scrub.scrub(text, contract)],
        })
    return out


def listing(contract: Contract) -> list[dict]:
    """Front matter of every lesson; an unreadable one is listed with its error."""
    out = []
    for path in files(contract):
        try:
            front, _ = catalog.split_front_matter(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            out.append({"file": str(path), "error": str(exc)})
            continue
        out.append({"file": str(path), **front})
    return out
