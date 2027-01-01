"""Find the contract, apply precedence in code and say what was loaded.

Discovery stops at the first hit: an explicit path, .creo/seo.toml in the
working directory, the path in .creo/pointer.toml there. Parent directories
are never searched.
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

from . import __version__, contract as contract_module, minischema
from .contract import Contract, ContractError, parse_engine_range
from .minischema import Problem

DEFAULTS_FILE = Path(__file__).resolve().parents[2] / "reference" / "defaults.toml"


class ResolveError(Exception):
    """No contract could be located."""

    def __init__(self, diagnosis: str):
        self.diagnosis = diagnosis
        super().__init__(diagnosis)


@dataclass
class Resolved:
    contract: Contract
    effective: dict
    clamped: list[str]
    loaded_files: list[Path]
    warnings: list[Problem]
    engine_version: str
    engine_ok: bool


def _absolute(path: Path) -> Path:
    return Path(os.path.abspath(path))


def _locate(arg: str | None, cwd: Path) -> tuple[Path, Path | None, list[Problem]]:
    """Return (contract path, pointer file used or None, pointer warnings)."""
    cwd = _absolute(cwd)
    if arg:
        path = _absolute(cwd / Path(arg).expanduser())
        if not path.is_file():
            raise ResolveError(f"No contract at the path given: {path}\n"
                               "Pass the path of a seo.toml file, or omit --contract.")
        return path, None, []
    direct = cwd / ".creo" / "seo.toml"
    if direct.is_file():
        return direct, None, []
    pointer = cwd / ".creo" / "pointer.toml"
    if pointer.is_file():
        return _follow_pointer(pointer, cwd)
    raise ResolveError(
        "No SEO contract found. Looked for:\n"
        "  1. a path given with --contract (none given)\n"
        f"  2. {direct} (not found)\n"
        f"  3. {pointer} (not found)\n"
        "Parent directories are not searched. Run the setup workflow, start in the directory "
        "that holds .creo/, or pass --contract.")


def _follow_pointer(pointer: Path, cwd: Path) -> tuple[Path, Path, list[Problem]]:
    try:
        data = contract_module.read_toml(pointer)
    except ContractError as exc:
        raise ResolveError(f"Pointer file is not usable: {pointer}\n  {exc.problems[0].message}") from None
    problems = minischema.validate(data, minischema.load_schema("pointer"))
    if minischema.errors(problems):
        found = "\n".join(f"  {p.path}: {p.message}" for p in minischema.errors(problems))
        raise ResolveError(f"Pointer file is not usable: {pointer}\n{found}")
    target = data["contract"]
    if Path(target).is_absolute():
        raise ResolveError(f"Pointer file is not usable: {pointer}\n"
                           "  contract: expected a relative path")
    path = _absolute(cwd / target)
    if not path.is_file():
        raise ResolveError(f"Pointer file {pointer} names a contract that does not exist:\n"
                           f"  contract: {path}")
    return path, pointer, minischema.warnings(problems)


def discover(arg: str | None, cwd: Path) -> Path:
    """Path of the contract file, or ResolveError."""
    return _locate(arg, Path(cwd))[0]


def load_defaults() -> dict:
    with DEFAULTS_FILE.open("rb") as handle:
        return tomllib.load(handle)


def engine_satisfies(range_text: str | None, version: str = __version__) -> bool:
    """True when the version meets every comparator; no range means any version."""
    if not range_text:
        return True
    actual = tuple(int(n) for n in version.split("."))
    operators = {">=": "__ge__", "<=": "__le__", ">": "__gt__", "<": "__lt__",
                 "==": "__eq__", "=": "__eq__", "!=": "__ne__"}
    for operator, wanted in parse_engine_range(range_text):
        width = max(len(actual), len(wanted))
        left = actual + (0,) * (width - len(actual))
        right = wanted + (0,) * (width - len(wanted))
        if not getattr(left, operators[operator])(right):
            return False
    return True


def _apply(key: str, rule: dict, value, stage: str) -> tuple[object, str | None]:
    """Keep the contract value when its direction allows it, else the default."""
    default, direction = rule["default"], rule["direction"]
    if direction == "lower" and value > default:
        return default, f"{key} = {value} is above the engine cap; using {default}"
    if direction == "higher" and value < default:
        return default, f"{key} = {value} is below the engine minimum; using {default}"
    if direction == "growth" and value > default and stage != "growth":
        return default, (f"{key} = {value} is allowed only in stage growth (stage is {stage}); "
                         f"using {default}")
    return value, None


def _precedence(contract: Contract) -> tuple[dict, list[str]]:
    defaults = load_defaults()
    effective, notes = {}, []
    for section in ("policy", "alarms", "cadence"):
        declared = contract.data.get(section, {})
        values = dict(declared)
        for key, rule in defaults.get(section, {}).items():
            if key not in declared:
                values[key] = rule["default"]
                continue
            values[key], note = _apply(f"{section}.{key}", rule, declared[key], contract.stage)
            if note:
                notes.append(note)
        if section == "cadence" and "audit_days" not in declared and "baseline_days" in declared:
            values["audit_days"] = values["baseline_days"]
        effective[section] = values
    floor = defaults["policy"]["hold_weeks"]["default"]
    for family in contract.families:
        if family.hold_weeks is not None and family.hold_weeks < floor:
            notes.append(f"families.{family.id}.hold_weeks = {family.hold_weeks} is below the engine "
                         f"minimum; using {floor}")
            family.hold_weeks = floor
    if "market" in contract.data:
        effective["market"] = {"competitors": contract.market.get("competitors", []),
                               "units_per_month": contract.market.get("units_per_month", "no cap"),
                               "rows_per_list": contract.market.get("rows_per_list", 250),
                               "ai_checks_per_month": contract.market.get("ai_checks_per_month",
                                                                          "no cap")}
    contract.effective_policy = effective["policy"]
    contract.effective_alarms = effective["alarms"]
    contract.effective_cadence = effective["cadence"]
    return effective, notes


def resolve(arg: str | None = None, cwd: Path | None = None) -> Resolved:
    """Discover, load and validate the contract, then apply precedence.

    Raises ResolveError (nothing found) or ContractError (found, not usable).
    """
    path, pointer, pointer_warnings = _locate(arg, Path(cwd) if cwd else Path.cwd())
    contract, contract_warnings = contract_module.load(path)
    effective, clamped = _precedence(contract)
    loaded = [pointer] if pointer else []
    loaded += [path, DEFAULTS_FILE, minischema.SCHEMA_DIR / "contract.schema.json"]
    return Resolved(
        contract=contract,
        effective=effective,
        clamped=clamped,
        loaded_files=loaded,
        warnings=pointer_warnings + contract_warnings,
        engine_version=__version__,
        engine_ok=engine_satisfies(contract.engine_range),
    )
