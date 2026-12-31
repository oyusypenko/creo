"""resolve, version and doctor."""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from .. import __version__, doctor, rolestate
from .. import path as journey
from ..contract import SUPPORTED_SCHEMAS
from ..resolver import Resolved, resolve


def register(subparsers) -> None:
    command = subparsers.add_parser("resolve", help="find the contract and print effective values")
    command.set_defaults(func=run_resolve)
    command = subparsers.add_parser("version", help="print the engine version")
    command.set_defaults(func=run_version)
    command = subparsers.add_parser("doctor", help="check the contract and what it points to")
    command.add_argument("--probe", action="store_true",
                         help="also run every adapter once and validate its output")
    command.set_defaults(func=run_doctor)


def _resolve(args) -> Resolved:
    return resolve(args.contract, Path(args.cwd) if args.cwd else None)


def _summary(resolved: Resolved) -> dict:
    contract = resolved.contract
    return {
        "contract": str(contract.path),
        "root": str(contract.root),
        "schema": contract.schema,
        "engine_version": resolved.engine_version,
        "engine_range": contract.engine_range,
        "engine_ok": resolved.engine_ok,
        "site": {"name": contract.name, "url": contract.url, "hosts": contract.hosts,
                 "stage": contract.stage, "locales": contract.locales,
                 "modules": sorted(contract.modules)},
        "families": [asdict(f) for f in contract.families],
        "paths": {role: [str(p) for p in contract.role_paths(role)]
                  for role in contract.data.get("paths", {})},
        "effective": resolved.effective,
        "clamped": resolved.clamped,
        "warnings": [asdict(p) for p in resolved.warnings],
        "loaded_files": [str(p) for p in resolved.loaded_files],
    }


def _print_resolved(resolved: Resolved) -> None:
    contract = resolved.contract
    state = "ok" if resolved.engine_ok else "OUTSIDE the contract's range"
    print(f"Contract: {contract.path}")
    print(f"Project root: {contract.root}")
    print(f"Site: {contract.name} ({contract.url}), stage {contract.stage}")
    print(f"Engine: {resolved.engine_version}, range {contract.engine_range or 'not set'}: {state}")
    print(f"Modules: {', '.join(sorted(contract.modules)) or 'none'}")
    print(f"Families: {', '.join(f.id for f in contract.families) or 'none'}")
    for section, values in resolved.effective.items():
        print(f"Effective {section}:")
        for key in sorted(values):
            print(f"  {key} = {values[key]}")
    for title, lines in (("Tightened by the engine", resolved.clamped),
                         ("Warnings", [f"{p.path}: {p.message}" for p in resolved.warnings])):
        if lines:
            print(f"{title}:")
            for line in lines:
                print(f"  {line}")
    print("Loaded files:")
    for path in resolved.loaded_files:
        print(f"  {path}")


def run_resolve(args) -> int:
    """Exit 1 when the installed engine is outside the contract's range."""
    resolved = _resolve(args)
    if args.json:
        print(json.dumps(_summary(resolved), indent=2))
    else:
        _print_resolved(resolved)
    return 0 if resolved.engine_ok else 1


def run_version(args) -> int:
    if args.json:
        print(json.dumps({"version": __version__, "schemas": list(SUPPORTED_SCHEMAS)}))
    else:
        print(__version__)
    return 0


def run_doctor(args) -> int:
    """Exit 1 when any check failed."""
    resolved = _resolve(args)
    today = datetime.now(timezone.utc).date().isoformat()
    checks = doctor.run(resolved, probe=args.probe, extra={"today": today})
    found = journey.compute(resolved, today, checks)
    failed = sum(c.status == "fail" for c in checks)
    warned = sum(c.status == "warn" for c in checks)
    if args.json:
        print(json.dumps({"contract": str(resolved.contract.path), "ok": not failed,
                          "failed": failed, "warnings": warned,
                          "checks": [asdict(c) for c in checks],
                          "roles": rolestate.states(resolved.contract),
                          "path": journey.document(found),
                          "loaded_files": [str(p) for p in resolved.loaded_files]}, indent=2))
    else:
        for check in checks:
            print(f"[{check.status:<4}] {check.id}: {check.message}")
            for line in check.detail:
                print(f"         {line}")
        print("Loaded files:")
        for path in resolved.loaded_files:
            print(f"  {path}")
        print(f"{failed} failed, {warned} warnings")
        print(journey.summary(found))
        print(journey.next_line(found))
    return 1 if failed else 0
