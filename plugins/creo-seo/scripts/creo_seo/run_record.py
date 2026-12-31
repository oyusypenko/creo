"""The run record: one CSV row per weekly run (PROJECT-CONTRACT.md section 6).

Rules enforced here:

* Standard columns keep their names and order; module columns follow; every
  other column starts with ``x_``. Columns are only added, at the end of their
  group.
* A missing number is never zero. An empty cell of a declared source is named
  in ``not_read`` as ``column:reason``; a column named there holds no value.
* One row per run_date, in ascending order. Old rows are never rewritten: an
  added column only inserts an empty cell into them.
"""

from __future__ import annotations

import csv
import io
import json
import math
import re
from datetime import date
from pathlib import Path

from . import credentials, envelope as envelope_module, runstore
from .contract import Contract
from .minischema import Problem

COLUMNS_FILE = Path(__file__).resolve().parents[2] / "reference" / "run-record-columns.json"
_SPEC = json.loads(COLUMNS_FILE.read_text(encoding="utf-8"))
STANDARD_COLUMNS: list[str] = [c["name"] for c in _SPEC["columns"]]
_FEEDS: dict[str, list[str]] = {c["name"]: c["capabilities"] for c in _SPEC["columns"]}
_MODULE_FEEDS: dict[str, list[str]] = {c["name"]: c["capabilities"] for c in _SPEC["module_columns"]}
_FAMILY_PREFIXES = ("listed.", "indexed_sample.")

RUN_STATES = ("full", "measure_only", "paused")
DATE_COLUMNS = ("google_data_date", "bing_data_date")
# Filled by the engine from the contract and the ledger, never by hand.
FIXED_COLUMNS = ("run_date", "engine_version", "stage", "run_state", "not_read")
# Columns the engine fills from the ledger, the alarms and the gate: never from a reading.
_OWN_COLUMNS = {*FIXED_COLUMNS, *(c["name"] for c in _SPEC["columns"] if c["group"] == "change")}
_TEXT_COLUMNS = {*FIXED_COLUMNS, *DATE_COLUMNS, "alarms", "change", "change_state",
                 "last_change_verdict", "change_id", "notes", "panel_version"}
# A capability that an adapter alone can provide.
_ADAPTER_PORTS = {"outcomes": "outcomes", "crawler_logs": "crawler_summary",
                  "assistant_usage": "assistant_usage", "family_counts": "family_counts"}
_VALUE_STATES = ("measured", "sampled", "estimated")


class RecordError(ValueError):
    """The row or the file cannot be written."""


def module_columns(contract: Contract) -> list[str]:
    """Columns the contract's modules add, in their order."""
    columns: list[str] = []
    if contract.has_module("programmatic"):
        columns += [f"{prefix}{f.id}" for prefix in _FAMILY_PREFIXES for f in contract.families]
    if contract.has_module("assistant-surface"):
        columns += ["assistant_calls_7d", "assistant_error_share"]
    if contract.has_module("offsite") or declared(contract, "ai_panel"):
        columns += ["panel_mention_rate", "panel_n", "panel_version"]
    return columns


def is_module_column(name: str) -> bool:
    return name in _MODULE_FEEDS or any(
        name.startswith(p) and len(name) > len(p) for p in _FAMILY_PREFIXES)


def feeds(column: str) -> list[str]:
    """The capabilities that can fill a column; empty for engine and owner columns."""
    for prefix in _FAMILY_PREFIXES:
        if column.startswith(prefix):
            return _MODULE_FEEDS[f"{prefix}<family>"]
    return _FEEDS.get(column) or _MODULE_FEEDS.get(column) or []


def declared(contract: Contract, capability: str) -> bool:
    """A source entry decides; without one an adapter (or the stats panel) declares it."""
    source = contract.source(capability)
    if source is not None:
        return source.get("access", "none") != "none"
    port = _ADAPTER_PORTS.get(capability)
    if port and contract.adapter(port):
        return True
    return capability == "outcomes" and bool(contract.stats)


def column_declared(contract: Contract, column: str) -> bool:
    return any(declared(contract, c) for c in feeds(column))


def parse_not_read(text: str) -> dict[str, str]:
    """``column:reason; column:reason``; an entry without a reason maps to ""."""
    entries = {}
    for part in filter(None, (p.strip() for p in (text or "").split(";"))):
        column, _, reason = part.partition(":")
        entries[column.strip()] = reason.strip()
    return entries


def _clean(text) -> str:
    """One line, no entry separator, no secrets."""
    return " ".join(credentials.redact(str(text)).replace(";", ",").split())


# -- reading -----------------------------------------------------------------

def _records(text: str) -> list[str]:
    """Split CSV text into records with their line ends; quoted newlines stay inside."""
    records, start, quoted = [], 0, False
    for index, char in enumerate(text):
        if char == '"':
            quoted = not quoted
        elif char == "\n" and not quoted:
            records.append(text[start:index + 1])
            start = index + 1
    if start < len(text):
        records.append(text[start:])
    return records


def _raw_fields(line: str) -> list[str]:
    """The fields of one record exactly as written, so joining restores the bytes."""
    fields, start, quoted = [], 0, False
    for index, char in enumerate(line):
        if char == '"':
            quoted = not quoted
        elif char == "," and not quoted:
            fields.append(line[start:index])
            start = index + 1
    fields.append(line[start:])
    return fields


def _table(path: Path) -> tuple[list[str], list[list[str]]]:
    try:
        text = Path(path).read_bytes().decode("utf-8-sig")
        rows = [r for r in csv.reader(io.StringIO(text, newline=""), strict=True) if r]
    except OSError as exc:
        raise RecordError(f"cannot read the run record: {path}: {exc.strerror}") from None
    except (UnicodeDecodeError, csv.Error) as exc:
        raise RecordError(f"not a UTF-8 CSV file: {path}: {exc}") from None
    return (rows[0], rows[1:]) if rows else ([], [])


def read(path: Path) -> list[dict[str, str]]:
    header, rows = _table(path)
    return [dict(zip(header, row)) for row in rows]


# -- validation --------------------------------------------------------------

def _header_problems(header: list[str]) -> list[Problem]:
    out = []
    if header[:len(STANDARD_COLUMNS)] != STANDARD_COLUMNS:
        missing = [c for c in STANDARD_COLUMNS if c not in header]
        what = f"missing: {', '.join(missing)}" if missing else "they are out of order"
        out.append(Problem("header", f"standard columns must come first, in order; {what}", "error"))
    for name in sorted({c for c in header if header.count(c) > 1}):
        out.append(Problem("header", f"column {name} appears twice", "error"))
    for name in header:
        if name not in STANDARD_COLUMNS and not is_module_column(name) and not name.startswith("x_"):
            out.append(Problem("header", f"project column {name!r} must start with x_", "error"))
    return out


def _is_date(text: str) -> bool:
    try:
        return date.fromisoformat(text).isoformat() == text
    except ValueError:
        return False


def _is_number(text: str) -> bool:
    try:
        return math.isfinite(float(text))
    except ValueError:
        return False


def row_problems(row: dict, contract: Contract, *, columns: list[str] | None = None,
                 where: str = "row") -> list[Problem]:
    """The value rules for one row. `columns` are those that must be explained when empty."""
    out = []

    def bad(column: str, message: str) -> None:
        out.append(Problem(f"{where}.{column}", message, "error"))

    if not _is_date(row.get("run_date", "")):
        bad("run_date", "expected a date YYYY-MM-DD")
    if row.get("run_state") not in RUN_STATES:
        bad("run_state", f"expected one of {', '.join(RUN_STATES)}")
    not_read = parse_not_read(row.get("not_read", ""))
    for column, reason in not_read.items():
        if not reason:
            bad("not_read", f"{column} has no reason; expected column:reason")
        if row.get(column):
            bad(column, "holds a value but is named in not_read")
    for column, text in row.items():
        if not text:
            continue
        if column in DATE_COLUMNS and not _is_date(text):
            bad(column, f"expected a date YYYY-MM-DD, got {text!r}")
        elif (column not in _TEXT_COLUMNS and not column.startswith("x_")
                and not _is_number(text)):
            bad(column, f"expected a number, got {text!r}")
    if row.get("run_state") == "paused":
        return out
    for column in STANDARD_COLUMNS if columns is None else columns:
        if not row.get(column) and column not in not_read and column_declared(contract, column):
            bad(column, "is empty, its source is declared and not_read does not name it")
    return out


def validate(path: Path, contract: Contract, *, strict_latest: bool = True) -> list[Problem]:
    """Problems of the whole file.

    An unexplained empty cell is an error in the latest row only: older rows
    may predate the declaration of their source, so there it is a warning.
    """
    try:
        header, rows = _table(path)
    except RecordError as exc:
        return [Problem("run_record", str(exc), "error")]
    if not header:
        return [Problem("header", "the file is empty", "error")]
    out = _header_problems(header)
    previous = ""
    for index, cells in enumerate(rows):
        where = f"rows[{index}]"
        if len(cells) != len(header):
            out.append(Problem(where, f"has {len(cells)} cells, the header has {len(header)}", "error"))
            continue
        row = dict(zip(header, cells))
        problems = row_problems(row, contract, where=where)
        if not (strict_latest and index == len(rows) - 1):
            problems = [Problem(p.path, p.message, "warning") if "is empty, its source" in p.message
                        else p for p in problems]
        out += problems
        run_date = row.get("run_date", "")
        if run_date <= previous:
            out.append(Problem(f"{where}.run_date",
                               "run_date must be unique and ascending", "error"))
        previous = run_date
    return out


# -- building ----------------------------------------------------------------

def _number_text(value) -> str:
    if isinstance(value, bool):
        raise RecordError(f"expected a number, got {value}")
    if isinstance(value, float):
        if not math.isfinite(value):
            raise RecordError(f"expected a finite number, got {value}")
        return str(int(value)) if value.is_integer() else repr(value)
    return str(value)


def _reading_order(key: str, wanted: list[str]) -> tuple:
    capability, _, variant = key.partition(".")
    rank = wanted.index(capability) if capability in wanted else len(wanted)
    return (rank, bool(variant), key)


def _from_readings(column: str, readings: dict[str, dict]) -> dict | None:
    """The value record for a column, or a not_read one explaining its absence.

    Any reading's summary may carry the column, whatever capability it belongs to.
    """
    wanted = feeds(column)
    explanation = None
    for key in sorted(readings, key=lambda k: _reading_order(k, wanted)):
        env = readings[key]
        own = key.partition(".")[0] in wanted
        record = (env.get("summary") or {}).get(column)
        if record is None and own and column in DATE_COLUMNS and env.get("data_through"):
            record = {"value": env["data_through"], "state": "measured"}
        if record is not None:
            if record.get("state") in _VALUE_STATES and record.get("value") is not None:
                return record
            explanation = explanation or {
                "state": "not_read",
                "reason": record.get("reason") or env.get("reason") or record.get("state")}
        elif own and explanation is None:
            reason = env.get("reason") if env.get("status") != "ok" else None
            explanation = {"state": "not_read",
                           "reason": reason or "the reading has no value for this column"}
    return explanation


def _change_columns(contract: Contract, run_date: str) -> dict[str, str]:
    """The change opened this run and verdicts given since the previous run."""
    from . import ledgers, verdict
    records = list(ledgers.current(ledgers.path(contract, "changes")).values())
    opened = [r for r in records if r.get("opened") == run_date]
    since = runstore.previous_run(contract, run_date)
    record_path = contract.role_path("run_record")
    if record_path is not None and record_path.is_file():
        earlier = [r.get("run_date", "") for r in read(record_path)]
        since = max([d for d in earlier if d < run_date] + [since or ""])
    verdicts = [f"{r['id']}:{r['verdict']}" for r in records
                if r.get("verdict") and (since or "") < str(r.get("verdict_date")) <= run_date]
    return {
        "change": _clean(" + ".join(r.get("statement", "") for r in opened)) or "none",
        "change_state": " + ".join(verdict.state_of(r) for r in opened),
        "change_id": " ".join(r["id"] for r in opened),
        "last_change_verdict": " ".join(verdicts),
    }


def _override(column: str, given) -> dict:
    record = dict(given) if isinstance(given, dict) else {"value": given, "state": "measured"}
    record.setdefault("state", "measured")
    if column in FIXED_COLUMNS:
        raise RecordError(f"{column} is filled by the engine and cannot be set")
    if record["state"] not in envelope_module.VALUE_STATES:
        raise RecordError(f"{column}: unknown value state {record['state']!r}")
    empty = record.get("value") in (None, "")
    if record["state"] in _VALUE_STATES:
        if empty:
            raise RecordError(f"{column}: state {record['state']} needs a value")
    elif not empty:
        raise RecordError(f"{column}: a value is never written for state {record['state']}")
    if record["state"] in ("not_read", "sampled") and not record.get("reason"):
        raise RecordError(f"{column}: state {record['state']} needs a reason"
                          + (" (the sample size)" if record["state"] == "sampled" else ""))
    return record


def build_row(contract: Contract, run_date: str, resolved, overrides: dict | None = None) -> dict:
    """Merge the `summary` blocks of this run's readings and the overrides into a row.

    A paused run (override key "run_state" = "paused") carries no measurements.
    """
    runstore.check_date(run_date)
    overrides = dict(overrides or {})
    run_state = overrides.pop("run_state", "full")
    if run_state not in RUN_STATES:
        raise RecordError(f"run_state: expected one of {', '.join(RUN_STATES)}")
    given = {column: _override(column, value) for column, value in overrides.items()}
    extra = [c for c in given if c not in STANDARD_COLUMNS]
    for column in extra:
        if not is_module_column(column) and not column.startswith("x_"):
            raise RecordError(f"unknown column {column!r}; a new project column must start with x_")
    modules = module_columns(contract)
    columns = STANDARD_COLUMNS + modules + [c for c in extra if c not in modules]
    row = dict.fromkeys(columns, "")
    row.update(run_date=run_date, engine_version=resolved.engine_version,
               stage=contract.stage, run_state=run_state)
    if run_state == "paused":
        if set(given) - {"notes"}:
            raise RecordError("a paused row carries no measurements; only notes can be set")
        note = given.get("notes", {}).get("value") or contract.schedule.get("paused_reason")
        if not note:
            raise RecordError("a paused row needs the pause reason in notes")
        row.update(notes=_clean(note), change="none")
        return row
    # Market readings come from a third-party service: they never reach the run record.
    readings = {name: env for name, env in runstore.list_readings(contract, run_date).items()
                if not name.startswith("market_")}
    row.update(_change_columns(contract, run_date))
    not_read, flags = {}, []
    for column in columns:
        known = column not in _OWN_COLUMNS and (column in STANDARD_COLUMNS or is_module_column(column))
        record = given.get(column) or (_from_readings(column, readings) if known else None)
        if record is None:
            if column_declared(contract, column):
                not_read[column] = "no reading saved this run"
            continue
        state = record["state"]
        if state in _VALUE_STATES:
            value = record["value"]
            if column in _TEXT_COLUMNS or column.startswith("x_"):
                row[column] = _clean(value) if column != "notes" else " ".join(str(value).split())
            else:
                text = value.strip() if isinstance(value, str) else _number_text(value)
                if not _is_number(text):
                    raise RecordError(f"{column}: expected a number, got {value!r}")
                row[column] = text
            if state != "measured":
                flags.append(f"{state}: {column}")
        else:
            row[column] = ""
            if state == "not_read" or column_declared(contract, column):
                not_read[column] = record.get("reason") or state
    row["not_read"] = "; ".join(f"{c}:{_clean(r)}" for c, r in not_read.items())
    row["notes"] = _clean_notes(row["notes"], flags)
    return row


def _clean_notes(notes: str, extra: list[str]) -> str:
    return credentials.redact(", ".join(filter(None, [notes, *extra])))


# -- appending ---------------------------------------------------------------

def _line(cells: list[str]) -> str:
    out = io.StringIO()
    csv.writer(out, lineterminator="").writerow(cells)
    return out.getvalue()


def _insert_at(header: list[str], column: str) -> int:
    """The end of the column's group: module columns go before project columns."""
    if not column.startswith("x_"):
        for index, name in enumerate(header):
            if name.startswith("x_"):
                return index
    return len(header)


def check_append(path: Path, row: dict, contract: Contract) -> list[str]:
    """Every reason why `append` would refuse the row."""
    problems = row_problems(row, contract,
                            columns=STANDARD_COLUMNS + module_columns(contract))
    out = [f"{p.path}: {p.message}" for p in problems]
    out += [f"{p.path}: {p.message}" for p in _header_problems(
        STANDARD_COLUMNS + [c for c in row if c not in STANDARD_COLUMNS])]
    if Path(path).is_file() and Path(path).stat().st_size:
        out += [f"{p.path}: {p.message}" for p in validate(path, contract, strict_latest=False)
                if p.level == "error"]
        dates = [r.get("run_date", "") for r in read(path)] if not out else []
        if row.get("run_date") in dates:
            out.append(f"a row for {row['run_date']} already exists; one row per run date")
        elif dates and row.get("run_date", "") < max(dates):
            out.append(f"the record already has a later row ({max(dates)}); rows are ascending")
    return out


def append(path: Path, row: dict, contract: Contract) -> None:
    """Write one row; raise RecordError instead of breaking a rule."""
    path = Path(path)
    refused = check_append(path, row, contract)
    if refused:
        raise RecordError("; ".join(refused))
    if path.is_file() and path.stat().st_size:
        lines = _records(path.read_bytes().decode("utf-8"))
    else:
        lines = [_line(STANDARD_COLUMNS + module_columns(contract)) + "\n"]
    end = "\r\n" if lines[0].endswith("\r\n") else "\n"
    table = []
    for line in lines:
        body = line.rstrip("\r\n")
        if body:
            table.append((_raw_fields(body), line[len(body):] or end))
        else:
            table.append((None, line))
    header = next(csv.reader([lines[0].rstrip("\r\n").lstrip("\ufeff")]))
    not_read = parse_not_read(row.get("not_read", ""))
    new = [c for c in row if c not in header and (row[c] != "" or c in not_read)]
    for column in new:
        at = _insert_at(header, column)
        header.insert(at, column)
        for number, (fields, _) in enumerate(table):
            if fields is not None:
                fields.insert(at, _line([column]) if number == 0 else "")
    text = "".join(ending if fields is None else ",".join(fields) + ending
                   for fields, ending in table)
    cells = [str(row.get(c, "")) for c in header]
    runstore.write_atomic(path, (text + _line(cells) + end).encode("utf-8"))
