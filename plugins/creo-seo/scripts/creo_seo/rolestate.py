"""Is a role file written, or does it only hold the engine's empty template?

``missing``: no file. ``template``: the file says nothing of its own.
``written``: it does. ``unknown``: it could not be read, which is never a pass
and never reported as empty. ``action_plan`` is not judged: the engine renders it.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

from . import approvals
from .contract import Contract

ROLES = ("local_rules", "facts", "approvals", "plan", "prompt_panel", "history")
# A new project has no history yet, so an empty one is not reported as a gap.
_MAY_BE_EMPTY = ("history",)
_TEMPLATES = Path(__file__).resolve().parents[2] / "templates"
_FILES = {"local_rules": "rules.md", "facts": "facts.md", "plan": "PLAN.md",
          "prompt_panel": "geo/prompts.toml", "history": "HISTORY.md"}
EMPTY_MESSAGE = "only the empty template, nothing is written yet"

_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
# What `ops render` writes into the plan is the engine's text, not the project's.
_ROUTINE = re.compile(r"<!-- creo:routine:start -->.*?<!-- creo:routine:end -->", re.DOTALL)
_SEPARATOR = re.compile(r"^\|?[\s:|-]*-[\s:|-]*\|?$")


def _content(text: str) -> tuple[list[str], int]:
    """(lines that are not headings, blanks, comments or table frames; table rows among them)."""
    lines = [line.strip() for line in _COMMENT.sub("", _ROUTINE.sub("", text)).splitlines()]
    frame = set()
    for index, line in enumerate(lines):
        if "|" in line and _SEPARATOR.match(line):
            frame |= {index, index - 1}
    kept = [line for index, line in enumerate(lines)
            if line and not line.startswith("#") and index not in frame]
    return kept, sum(line.startswith("|") for line in kept)


def _prompts(text: str) -> set[str]:
    found = tomllib.loads(text).get("prompts", [])
    return {str(p.get("text", "")).strip() for p in found if isinstance(p, dict)} - {""}


def _file_state(role: str, path: Path) -> str:
    try:
        text = path.read_text(encoding="utf-8-sig")
        template = (_TEMPLATES / _FILES[role]).read_text(encoding="utf-8")
        if role == "prompt_panel":
            return "written" if _prompts(text) - _prompts(template) else "template"
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
        return "unknown"
    lines, rows = _content(text)
    if role == "facts":
        return "written" if rows else "template"
    known = set(_content(template)[0])
    return "written" if any(line not in known for line in lines) else "template"


def state(contract: Contract, role: str) -> str:
    paths = [p for p in contract.role_paths(role) if p.is_file()]
    if not paths:
        return "missing"
    if role == "approvals":
        try:
            return "written" if approvals.load(contract) else "template"
        except approvals.ApprovalsError:
            return "unknown"
    found = [_file_state(role, path) for path in paths]
    return next((s for s in ("written", "unknown") if s in found), "template")


def states(contract: Contract) -> dict[str, str]:
    """The state of every judged role the contract maps."""
    return {role: state(contract, role) for role in ROLES if contract.role_paths(role)}


def empty(contract: Contract) -> list[str]:
    return [role for role, found in states(contract).items()
            if found == "template" and role not in _MAY_BE_EMPTY]
