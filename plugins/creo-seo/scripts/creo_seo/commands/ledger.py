"""Command group ``ledger``: show and validate the append-only ledgers."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from .. import approvals, ledgers
from ..resolver import resolve


def register(subparsers) -> None:
    group = subparsers.add_parser("ledger", help="the append-only ledgers")
    commands = group.add_subparsers(dest="ledger_command", required=True)
    show = commands.add_parser("show", help="print one ledger")
    show.add_argument("name", choices=ledgers.NAMES)
    show.add_argument("--current", action="store_true",
                      help="changes, action-items: the latest line per id; daily: per date")
    show.set_defaults(func=run_show)
    check = commands.add_parser("validate", help="check every line of the ledgers")
    check.set_defaults(func=run_validate)
    incoming = commands.add_parser("check-import",
                                   help="check converted lines before they are appended")
    incoming.add_argument("--file", required=True, metavar="FILE", help="JSON Lines")
    incoming.add_argument("--ledger", choices=ledgers.NAMES, default="console-actions")
    incoming.set_defaults(func=run_check_import)


def _contract(args):
    return resolve(args.contract, Path(args.cwd) if args.cwd else None).contract


def run_show(args) -> int:
    try:
        path = ledgers.path(_contract(args), args.name)
        if args.current and args.name == "console-actions":
            raise ledgers.LedgerError("--current does not apply to the console-actions ledger")
        key = "date" if args.name == "daily" else "id"
        records = (list(ledgers.current(path, key).values()) if args.current
                   else ledgers.read_all(path))
    except ledgers.LedgerError as exc:
        print(exc, file=sys.stderr)
        if args.json:
            print(json.dumps({"ok": False, "reason": str(exc)}))
        return exc.code
    if args.json:
        print(json.dumps({"ledger": args.name, "path": str(path), "records": records}))
    else:
        for record in records:
            print(json.dumps(record, ensure_ascii=False))
    return 0


def run_validate(args) -> int:
    """Exit 1 when a line cannot be read or does not match its schema."""
    contract = _contract(args)
    problems: list[str] = []
    for name in ledgers.NAMES:
        try:
            problems += ledgers.check_lines(ledgers.path(contract, name), name)
        except ledgers.LedgerError as exc:
            if exc.code == 3:
                print(exc, file=sys.stderr)
                if args.json:
                    print(json.dumps({"ok": False, "reason": str(exc)}))
                return 3
            problems.append(str(exc))
    if args.json:
        print(json.dumps({"ok": not problems, "problems": problems}))
    else:
        print("\n".join(problems) or "ledgers are valid")
    return 1 if problems else 0


def _never_counts(path: Path) -> list[str]:
    """console-actions lines that pass the schema but that no cap would ever see."""
    out = []
    for number, record in enumerate(ledgers.read_all(path), 1):
        action, target = record.get("action"), str(record.get("target", ""))
        if action not in approvals.ACTIONS:
            out.append(f"{path}: record {number}: action: not an action of the engine, "
                       "so it counts towards no cap")
        elif action == "console.request_indexing" and "://" not in target:
            out.append(f"{path}: record {number}: target: not a full URL, so it blocks "
                       "no repeat")
    return out


def run_check_import(args) -> int:
    """Read only. Exit 1 a line is not usable, 2 the file cannot be read."""
    path = Path(args.file)
    if args.cwd and not path.is_absolute():
        path = Path(args.cwd) / path
    try:
        if not path.is_file():
            raise ledgers.LedgerError(f"{path}: no such file")
        count = len(ledgers.read_all(path))
        problems = ledgers.check_lines(path, args.ledger)
        if args.ledger == "console-actions":
            problems += _never_counts(path)
    except ledgers.LedgerError as exc:
        print(exc, file=sys.stderr)
        if args.json:
            print(json.dumps({"ok": False, "reason": str(exc)}))
        return exc.code
    if not count:
        problems.append(f"{path}: no lines to check")
    if args.json:
        print(json.dumps({"ok": not problems, "lines": count, "problems": problems}))
    else:
        print("\n".join(problems) or f"{count} line(s) are valid; nothing was appended")
    return 1 if problems else 0
