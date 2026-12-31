"""The run store: one folder per weekly run under the contract's runs folder.

Layout: ``<runs_dir>/<YYYY-MM-DD>/`` holds ``readings/<capability>[.<variant>].json``,
``plan.json``, ``checks/``, ``lists/`` and ``report.md``. A folder is created on
the first write only, a reading is validated before it is stored and is never
overwritten unless the caller says so, and no name can leave the run folder.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from datetime import date
from pathlib import Path

from . import credentials, envelope as envelope_module, minischema
from .contract import Contract

_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")


class RunStoreError(ValueError):
    """The run store refuses a read or a write."""


def engine_home() -> Path:
    """The engine's user-level folder; never inside a project."""
    return credentials.engine_home()


def check_date(text: str) -> str:
    """A run date is exactly YYYY-MM-DD; anything else is refused."""
    try:
        if date.fromisoformat(text).isoformat() == text:
            return text
    except (TypeError, ValueError):
        pass
    raise RunStoreError(f"not a date in the form YYYY-MM-DD: {text!r}")


def runs_dir(contract: Contract) -> Path:
    """The mapped runs folder, else the folder of the run record."""
    mapped = contract.role_path("runs_dir")
    if mapped is not None:
        return mapped
    record = contract.role_path("run_record")
    if record is None:
        raise RunStoreError("the contract maps neither paths.runs_dir nor paths.run_record")
    return record.parent


def run_dir(contract: Contract, run_date: str, create: bool = False) -> Path:
    path = runs_dir(contract) / check_date(run_date)
    if create:
        path.mkdir(parents=True, exist_ok=True)
    return path


def write_atomic(path: Path, data: bytes) -> None:
    """Replace a file in one step, keeping the mode of an existing one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = path.stat().st_mode & 0o777 if path.exists() else 0o644
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
    try:
        with os.fdopen(handle, "wb") as out:
            out.write(data)
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _inside(contract: Contract, run_date: str, relative: str) -> Path:
    parts = Path(relative).parts
    if not parts or Path(relative).is_absolute() or ".." in parts:
        raise RunStoreError(f"not a path inside the run folder: {relative!r}")
    return run_dir(contract, run_date).joinpath(*parts)


def save_json(contract: Contract, run_date: str, relative: str, data) -> Path:
    path = _inside(contract, run_date, relative)
    text = json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    write_atomic(path, text.encode("utf-8"))
    return path


def load_json(contract: Contract, run_date: str, relative: str):
    """The stored document, or None when there is none."""
    path = _inside(contract, run_date, relative)
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise RunStoreError(f"not valid JSON: {path}: {exc}") from None


def _reading_name(capability: str, variant: str | None) -> str:
    for name in (capability, variant):
        if name is not None and not _NAME.match(name):
            raise RunStoreError(f"not a usable reading name: {name!r}")
    return capability if variant is None else f"{capability}.{variant}"


def save_reading(contract: Contract, run_date: str, capability: str, envelope: dict,
                 variant: str | None = None, *, replace: bool = False) -> Path:
    """Store a reading: a valid envelope whose port is the capability name."""
    name = _reading_name(capability, variant)
    broken = minischema.errors(envelope_module.validate(envelope))
    if broken:
        detail = "; ".join(f"{p.path or '(root)'}: {p.message}" for p in broken[:5])
        raise RunStoreError(f"{name}: not a valid envelope: {detail}")
    if envelope["port"] != capability:
        raise RunStoreError(f"{name}: the envelope answers for port {envelope['port']!r}")
    relative = f"readings/{name}.json"
    if not replace and _inside(contract, run_date, relative).exists():
        raise RunStoreError(f"a reading {name} already exists for {run_date}")
    return save_json(contract, run_date, relative, envelope)


def load_reading(contract: Contract, run_date: str, capability: str,
                 variant: str | None = None) -> dict | None:
    return load_json(contract, run_date, f"readings/{_reading_name(capability, variant)}.json")


def list_readings(contract: Contract, run_date: str) -> dict[str, dict]:
    """Every stored reading, keyed "<capability>[.<variant>]"."""
    folder = run_dir(contract, run_date) / "readings"
    return {path.stem: load_json(contract, run_date, f"readings/{path.name}")
            for path in sorted(folder.glob("*.json"))}


def unattended(contract: Contract, run_date: str) -> bool:
    """Does plan.json of this run date say the run is unattended?

    A plan that cannot be read counts as unattended: the answer only ever
    withholds a session permission.
    """
    try:
        path = run_dir(contract, run_date) / "plan.json"
    except RunStoreError:
        return False  # no runs folder or no such date: there is no plan
    if not path.is_file():
        return False
    try:
        plan = load_json(contract, run_date, "plan.json")
    except (OSError, RunStoreError):
        return True
    return not isinstance(plan, dict) or bool(plan.get("unattended"))


def previous_run(contract: Contract, before: str) -> str | None:
    """The latest run folder dated before `before`."""
    check_date(before)
    base = runs_dir(contract)
    if not base.is_dir():
        return None
    found = []
    for path in base.iterdir():
        if path.is_dir() and path.name < before:
            try:
                found.append(check_date(path.name))
            except RunStoreError:
                continue
    return max(found, default=None)
