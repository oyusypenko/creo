"""Append-only JSON Lines ledgers (PROJECT-CONTRACT.md section 8).

Rules enforced here: a line is only ever added, never rewritten; every new
line matches schemas/ledger-<name>.schema.json; a verdict is a new line with
the same id and the latest line per id is the current one; a line that cannot
be read is reported with its number and stops the caller, because caps and
holds cannot be checked against a ledger that is partly unknown.
"""

from __future__ import annotations

import contextlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from . import minischema

try:
    import fcntl
except ImportError:  # pragma: no cover - not available on Windows
    fcntl = None

NAMES = ("changes", "console-actions", "action-items", "daily")


class LedgerError(Exception):
    """A ledger cannot be used. ``code`` is the exit code: 2 broken, 3 not mapped."""

    def __init__(self, message: str, code: int = 2):
        self.code = code
        super().__init__(message)


def today_utc() -> str:
    """The default for every injectable "today"."""
    return datetime.now(timezone.utc).date().isoformat()


def path(contract, name: str) -> Path:
    """The ledger file below the contract's ledgers_dir; it need not exist."""
    if name not in NAMES:
        raise LedgerError(f"unknown ledger {name!r}; expected one of: {', '.join(NAMES)}")
    directory = contract.role_path("ledgers_dir")
    if directory is None:
        raise LedgerError("paths.ledgers_dir is not mapped in the contract", code=3)
    return directory / f"{name}.jsonl"


def _reject_constant(name: str) -> None:
    raise ValueError(f"{name} is not valid JSON")


def _numbered(p: Path) -> list[tuple[int, dict]]:
    """(line number, record) for every non-blank line."""
    try:
        text = Path(p).read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    except (OSError, UnicodeDecodeError) as exc:
        raise LedgerError(f"{p}: cannot read the ledger: {exc}") from None
    out = []
    for number, line in enumerate(text.split("\n"), 1):
        if not line.strip():
            continue
        try:
            record = json.loads(line, parse_constant=_reject_constant)
        except (ValueError, RecursionError) as exc:
            raise LedgerError(f"{p}: line {number} is not valid JSON ({exc})") from None
        if not isinstance(record, dict):
            raise LedgerError(f"{p}: line {number} is not a JSON object")
        out.append((number, record))
    return out


def read_all(p: Path) -> list[dict]:
    """Every line in file order; a missing file is an empty ledger."""
    return [record for _, record in _numbered(p)]


def current(p: Path, key: str = "id") -> dict[str, dict]:
    """The latest line per ``key`` wins."""
    out: dict[str, dict] = {}
    for number, record in _numbered(p):
        value = record.get(key)
        if not isinstance(value, str) or not value:
            raise LedgerError(f"{p}: line {number} has no {key!r}")
        out[value] = record
    return out


def check_lines(p: Path, schema_name: str) -> list[str]:
    """Schema errors of the existing lines, each with its line number."""
    schema = minischema.load_schema(f"ledger-{schema_name}")
    return [f"{p}: line {number}: {problem.path or '(line)'}: {problem.message}"
            for number, record in _numbered(p)
            for problem in minischema.errors(minischema.validate(record, schema))]


@contextlib.contextmanager
def locked(directory: Path):
    """Hold a lock on the ledger folder, so that "check, then append" is one step.

    Locks the directory itself: nothing is created when the action is refused.
    """
    if fcntl is None or not Path(directory).is_dir():
        yield
        return
    handle = os.open(directory, os.O_RDONLY)
    try:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield
    finally:
        os.close(handle)


def append(p: Path, record: dict, schema_name: str) -> None:
    """Validate and add one line; creates the file and folder on first write."""
    schema = minischema.load_schema(f"ledger-{schema_name}")
    broken = minischema.errors(minischema.validate(record, schema))
    if broken:
        detail = "; ".join(f"{b.path or '(line)'}: {b.message}" for b in broken)
        raise LedgerError(f"{p}: the record is not valid: {detail}")
    try:
        line = json.dumps(record, allow_nan=False, ensure_ascii=False) + "\n"
    except ValueError as exc:
        raise LedgerError(f"{p}: the record is not valid: {exc}") from None
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    data = line.encode("utf-8")
    handle = os.open(p, os.O_RDWR | os.O_APPEND | os.O_CREAT, 0o644)
    try:
        size = os.fstat(handle).st_size
        if size and os.pread(handle, 1, size - 1) != b"\n":
            data = b"\n" + data  # never glue a record to an unfinished line
        while data:
            data = data[os.write(handle, data):]
    finally:
        os.close(handle)
