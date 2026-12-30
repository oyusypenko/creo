"""Find the migrations that apply to a project and show what they would add.

A migration is a module `plugins/creo-seo/migrations/NNNN_name.py` with ID,
TITLE, applies(root) -> list of evidence paths, propose(root, **options) ->
dict and apply(proposal) -> list of files created. A migration previews first;
it creates new files only and never moves, edits or deletes a project file.
"""

from __future__ import annotations

import difflib
import importlib.util
from pathlib import Path
from types import ModuleType

MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "migrations"


def load_migrations() -> list[ModuleType]:
    """Every migration, in number order."""
    out = []
    for path in sorted(MIGRATIONS_DIR.glob("[0-9][0-9][0-9][0-9]_*.py")):
        spec = importlib.util.spec_from_file_location(f"creo_seo_migration_{path.stem}", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        out.append(module)
    return out


def status(root: Path) -> list[dict]:
    out = []
    for module in load_migrations():
        evidence = module.applies(Path(root))
        out.append({"id": module.ID, "title": module.TITLE, "applies": bool(evidence), "evidence": evidence})
    return out


def new_file_diff(relative: str, content: str) -> str:
    """Unified diff that adds one file."""
    lines = difflib.unified_diff([], content.splitlines(keepends=True), "/dev/null", f"b/{relative}")
    return "".join(line if line.endswith("\n") else line + "\n" for line in lines)


def propose(root: Path, **options) -> list[tuple[ModuleType, dict]]:
    """(migration, proposal) for every migration that applies."""
    return [(module, module.propose(Path(root), **options))
            for module in load_migrations() if module.applies(Path(root))]
