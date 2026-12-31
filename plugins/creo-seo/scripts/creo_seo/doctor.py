"""Health checks of a resolved contract.

Built-in checks live here. Other parts of the engine add checks by placing a
module with `checks(resolved, options) -> list[Check]` in creo_seo.doctor_checks.
"""

from __future__ import annotations

import importlib
import os
import pkgutil
import shlex
import shutil
import tempfile
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

from . import doctor_checks, ports, rolestate
from .contract import CAPABILITIES, SEARCH_CAPABILITIES, Contract
from .resolver import Resolved

DIRECTORY_ROLES = ("runs_dir", "ledgers_dir", "drafts_dir", "upstream_outbox")
# A missing file for one of these roles is a warning, not a failure.
OPTIONAL_ROLES = ("runs_dir", "drafts_dir", "upstream_outbox", "product_context", "prompt_panel")
WEEKLY_ROLES = ("run_record", "plan", "approvals", "ledgers_dir", "facts")
INTERPRETERS = ("python", "python3", "node", "bash", "sh", "ruby", "deno", "bun")
SCRIPT_SUFFIXES = (".py", ".js", ".mjs", ".cjs", ".ts", ".sh", ".rb")


@dataclass
class Check:
    id: str
    status: str  # "ok" | "warn" | "fail" | "skip" | "info"
    message: str
    detail: list[str] = field(default_factory=list)


def run(resolved: Resolved, *, probe: bool = False, extra: dict | None = None) -> list[Check]:
    """All built-in checks followed by those of every doctor_checks module."""
    contract = resolved.contract
    checks = [_check_schema(resolved), _check_engine(resolved)]
    if resolved.clamped:
        checks.append(Check("contract.clamped", "warn",
                            "contract values were tightened to engine limits", list(resolved.clamped)))
    checks += _check_paths(contract)
    adapters = _check_adapters(contract)
    checks += adapters
    if probe:
        broken = {c.id.split(".", 1)[1] for c in adapters if c.status == "fail"}
        checks += _probe_adapters(contract, broken)
    checks.append(_capability_matrix(contract))
    checks.append(_conformance(resolved))
    checks += _extension_checks(resolved, {"probe": probe, **(extra or {})})
    return checks


def _check_schema(resolved: Resolved) -> Check:
    number = resolved.contract.schema
    if resolved.warnings:
        return Check("contract.schema", "warn", f"schema {number} is valid with warnings",
                     [f"{p.path}: {p.message}" for p in resolved.warnings])
    return Check("contract.schema", "ok", f"contract matches schema {number}")


def _check_engine(resolved: Resolved) -> Check:
    wanted = resolved.contract.engine_range
    version = resolved.engine_version
    if not wanted:
        return Check("engine.range", "warn", f"no `engine` range in the contract; engine is {version}")
    if resolved.engine_ok:
        return Check("engine.range", "ok", f"engine {version} is inside {wanted}")
    return Check("engine.range", "fail",
                 f"installed engine {version} is outside the contract's range {wanted}; "
                 "update the plugin or the `engine` field")


def _check_paths(contract: Contract) -> list[Check]:
    checks = []
    roles = list(contract.data.get("paths", {}))
    for role in roles:
        for path in contract.role_paths(role):
            checks.append(_path_check(role, path, directory=role in DIRECTORY_ROLES,
                                      optional=role in OPTIONAL_ROLES))
    no_fetch = contract.data.get("policy", {}).get("no_fetch_file")
    if no_fetch:
        checks.append(_path_check("no_fetch_file", contract.root / no_fetch))
    return checks


def _path_check(role: str, path: Path, *, directory: bool = False, optional: bool = False) -> Check:
    check_id = f"paths.{role}"
    if path.is_dir() if directory else path.is_file():
        return Check(check_id, "ok", f"{path} exists")
    kind = "directory" if directory else "file"
    if path.exists():
        return Check(check_id, "fail", f"{path} is not a {kind}, which paths.{role} expects")
    return Check(check_id, "warn" if optional else "fail", f"mapped {kind} does not exist: {path}")


def _adapter_problem(command: str, root: Path) -> str | None:
    """Why the adapter cannot start, or None."""
    try:
        words = shlex.split(command)
    except ValueError as exc:
        return f"cannot be split into words ({exc})"
    if not words:
        return "is empty"
    program = words[0]
    if os.sep in program or "/" in program:
        target = root / program
        if not target.is_file():
            return f"program does not exist: {target}"
        if not os.access(target, os.X_OK):
            return f"program is not executable: {target}"
    elif not shutil.which(program):
        return f"program is not on PATH: {program}"
    if Path(program).name in INTERPRETERS:
        script = next((w for w in words[1:] if not w.startswith("-")), None)
        if script and script.endswith(SCRIPT_SUFFIXES) and not (root / script).is_file():
            return f"script does not exist: {root / script}"
    return None


def _check_adapters(contract: Contract) -> list[Check]:
    checks = []
    for port, command in contract.data.get("adapters", {}).items():
        problem = _adapter_problem(command, contract.root)
        if problem:
            checks.append(Check(f"adapter.{port}", "fail", f"adapters.{port}: {problem}"))
        else:
            checks.append(Check(f"adapter.{port}", "ok", f"adapters.{port} resolves"))
    return checks


def _probe_adapters(contract: Contract, broken: set[str]) -> list[Check]:
    """Run each adapter once over the last 7 days and validate what it prints."""
    adapters = contract.data.get("adapters", {})
    if not adapters:
        return []
    try:
        from . import envelope
    except ImportError as exc:
        return [Check("probe", "skip", f"cannot probe: envelope module is not available ({exc})")]
    end = date.today() - timedelta(days=1)
    window = ["--from", (end - timedelta(days=6)).isoformat(), "--to", end.isoformat()]
    checks = []
    with tempfile.TemporaryDirectory() as scratch:
        urls = Path(scratch) / "urls.txt"
        urls.write_text(contract.url + "\n", encoding="utf-8")
        for port, command in adapters.items():
            check_id = f"probe.{port}"
            if port in broken:
                checks.append(Check(check_id, "skip", "not probed: the command does not resolve"))
                continue
            args = window + (["--urls", str(urls)] if port == "index_policy" else [])
            try:
                reply = envelope.run_adapter(command, port, args, cwd=contract.root)
            except (envelope.AdapterError, OSError, ValueError) as exc:
                checks.append(Check(check_id, "fail", f"adapters.{port} did not return a valid envelope",
                                    [str(exc)]))
                continue
            if reply.get("status") == "unavailable":
                checks.append(Check(check_id, "warn", f"{port} is unavailable right now: "
                                                      f"{reply.get('reason')}"))
            else:
                checks.append(Check(check_id, "ok", f"{port} returned a valid envelope "
                                                    f"(status {reply.get('status')})"))
    return checks


def _declared(contract: Contract, capability: str) -> bool:
    source = contract.source(capability)
    return bool(source) and source.get("access", "none") != "none"


def _capability_matrix(contract: Contract) -> Check:
    lines = []
    for capability in CAPABILITIES:
        source = contract.source(capability)
        if capability == "algorithm_updates":
            state = "declared absent" if (source or {}).get("access") == "none" else "built in"
        elif source is None:
            state = "not declared"
        elif source["access"] == "none":
            state = "declared absent"
        else:
            state = f"declared, access {source['access']}"
        lines.append(f"{capability}: {state}")
    count = sum(_declared(contract, c) for c in CAPABILITIES)
    return Check("capabilities", "ok", f"{count} capabilities declared", lines)


def _level_gaps(contract: Contract) -> list[list[str]]:
    """What is missing for C1, C2, C3 and C4, in that order."""
    def mapped(role: str) -> bool:
        path = contract.role_path(role)
        return path is not None and path.exists()

    c1 = [f"paths.{role}" for role in WEEKLY_ROLES if not mapped(role)]
    if contract.stage != "prelaunch" and not any(_declared(contract, c) for c in SEARCH_CAPABILITIES):
        c1.append("a search source")
    if not ports.satisfied(contract, "live_check"):
        c1.append("adapters.live_check")
    c2 = [] if contract.families else ["families"]
    c2 += [f"adapters.{p}" for p in ("family_counts", "index_policy")
           if not ports.satisfied(contract, p)]
    c3 = [] if contract.funnel else ["funnel"]
    if not ports.satisfied(contract, "outcomes"):
        c3.append("outcomes (adapters.outcomes, sources.outcomes or stats)")
    c4 = []
    if not ports.satisfied(contract, "crawler_summary"):
        c4.append("adapters.crawler_summary")
    if not mapped("prompt_panel"):
        c4.append("paths.prompt_panel")
    if contract.has_module("assistant-surface") and not ports.satisfied(contract,
                                                                       "assistant_usage"):
        c4.append("adapters.assistant_usage")
    return [c1, c2, c3, c4]


def conformance(resolved: Resolved) -> dict:
    """Highest level reached (levels are cumulative) and what the next one needs.

    ``{"level": "C1", "next_level": "C2" | None, "needs": [...], "gaps": {level: [...]}}``
    """
    gaps = _level_gaps(resolved.contract)
    level = 0
    while level < len(gaps) and not gaps[level]:
        level += 1
    last = level == len(gaps)
    return {"level": f"C{level}", "next_level": None if last else f"C{level + 1}",
            "needs": [] if last else list(gaps[level]),
            "gaps": {f"C{n}": list(missing) for n, missing in enumerate(gaps, 1) if missing}}


def _conformance(resolved: Resolved) -> Check:
    found = conformance(resolved)
    detail = [f"{level} needs: {', '.join(missing)}" for level, missing in found["gaps"].items()]
    # The levels ask that files exist; an empty one is said beside the level.
    empty = len(rolestate.empty(resolved.contract))
    note = f" ({empty} role file(s) still empty)" if empty else ""
    return Check("conformance", "ok", f"conformance level {found['level']}{note}", detail)


def _extension_checks(resolved: Resolved, options: dict) -> list[Check]:
    checks = []
    for info in pkgutil.iter_modules(doctor_checks.__path__):
        name = f"{doctor_checks.__name__}.{info.name}"
        try:
            function = getattr(importlib.import_module(name), "checks", None)
            if function:
                checks += function(resolved, options)
        except Exception as exc:  # one broken check must not hide the others
            checks.append(Check(f"doctor_checks.{info.name}", "fail",
                                f"check module crashed: {type(exc).__name__}: {exc}"))
    return checks
