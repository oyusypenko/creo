"""Command group ``catalog``: read, check and index the issue catalog."""

from __future__ import annotations

import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

from .. import catalog
from ..resolver import resolve


def register(subparsers) -> None:
    group = subparsers.add_parser("catalog", help="the catalog of known SEO and GEO problems")
    commands = group.add_subparsers(dest="catalog_command", required=True)

    def add(name: str, func, text: str):
        command = commands.add_parser(name, help=text)
        command.set_defaults(func=func)
        return command

    command = add("list", run_list, "list entries")
    command.add_argument("--class", dest="cls", metavar="CLASS")
    command.add_argument("--module", metavar="MODULE")
    command.add_argument("--all", action="store_true", help="include retired entries")
    add("show", run_show, "print one entry").add_argument("id")
    add("applicable", run_applicable, "entries that run on the contract's site")
    add("validate", run_validate, "check every entry file")
    add("index", run_index, "check or write INDEX.md and index.json").add_argument(
        "--write", action="store_true")
    add("stale", run_stale, "entries not verified for six months").add_argument(
        "--today", metavar="YYYY-MM-DD", type=date.fromisoformat)


def _print(args, data: dict, lines: list[str]) -> None:
    print(json.dumps(data, indent=2) if args.json else "\n".join(lines))


def run_list(args) -> int:
    entries = [e for e in catalog.load()[0]
               if (args.all or e.status == "active")
               and (not args.cls or e.cls == args.cls)
               and (not args.module or args.module in e.modules)]
    _print(args, {"entries": [e.front() for e in entries]},
           [f"{e.id}  {e.cls:<12} {e.title}" for e in entries] or ["no entries match"])
    return 0


def run_show(args) -> int:
    entry = next((e for e in catalog.load()[0] if e.id == args.id.upper()), None)
    if entry is None:
        print(f"no catalog entry {args.id}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps({**entry.front(), "sections": entry.sections}, indent=2))
    else:
        print(entry.path.read_text(encoding="utf-8"), end="")
    return 0


def run_applicable(args) -> int:
    resolved = resolve(args.contract, Path(args.cwd) if args.cwd else None)
    rows = catalog.applicable(resolved)
    disabled = resolved.contract.disabled_checks
    _print(args, {"entries": rows, "disabled": disabled},
           [f"{r['id']}  {r['mark']:<34} {r['title']}" for r in rows]
           + [f"disabled: {key} ({reason})" for key, reason in sorted(disabled.items())]
           + [f"{len(rows)} applicable, {len(disabled)} disabled"])
    return 0


def run_validate(args) -> int:
    """Exit 1 on any format problem."""
    problems = catalog.validate()
    _print(args, {"ok": not problems, "problems": [f"{p.path}: {p.message}" for p in problems]},
           [f"{p.path}: {p.message}" for p in problems]
           + [f"{len(catalog.entry_files())} entries, {len(problems)} problems"])
    return 1 if problems else 0


def run_index(args) -> int:
    """Without --write: exit 1 when the checked-in index is out of date."""
    if args.write:
        if catalog.load()[1]:
            print("fix the entries first: run catalog validate", file=sys.stderr)
            return 1
        paths = [str(p) for p in catalog.write_index()]
        _print(args, {"written": paths}, [f"wrote {p}" for p in paths])
        return 0
    stale = catalog.index_differences()
    _print(args, {"ok": not stale, "out_of_date": stale},
           [f"out of date: {name}" for name in stale] or ["the index is up to date"])
    return 1 if stale else 0


def run_stale(args) -> int:
    """Exit 1 when an entry needs to be verified again."""
    today = args.today or datetime.now(timezone.utc).date()
    entries = catalog.stale(today)
    _print(args, {"today": today.isoformat(),
                  "stale": [{"id": e.id, "last_verified": e.last_verified} for e in entries]},
           [f"{e.id}  last verified {e.last_verified}  {e.title}" for e in entries]
           or ["no entry is older than six months"])
    return 1 if entries else 0
