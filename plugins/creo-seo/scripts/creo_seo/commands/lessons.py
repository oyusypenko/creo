"""Command group ``lessons``: the project's outbox of proposed catalog changes."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from .. import lessons
from ..resolver import resolve


def register(subparsers) -> None:
    group = subparsers.add_parser("lessons", help="lessons proposed for the catalog")
    commands = group.add_subparsers(dest="lessons_command", required=True)
    new = commands.add_parser("new", help="write a draft into the outbox")
    new.add_argument("--catalog-id", default="new", metavar="ID|new")
    new.add_argument("--class", dest="cls", metavar="CLASS")
    new.add_argument("--module", action="append", metavar="MODULE")
    new.add_argument("--stage")
    new.add_argument("--evidence", default="check", choices=["controlled", "before-after", "check"])
    new.add_argument("--change-id", action="append", metavar="ID")
    new.add_argument("--kind",
                     choices=["new_entry", "entry_change", "recipe_fix", "rule_check_date"])
    for name in ("symptom", "tried", "result", "proposed"):
        new.add_argument(f"--{name}", default="", metavar="TEXT")
    new.add_argument("--today", metavar="YYYY-MM-DD")
    new.set_defaults(func=run_new)
    check = commands.add_parser("check", help="validate and scrub lessons")
    check.add_argument("file", nargs="?", metavar="FILE")
    check.set_defaults(func=run_check)
    commands.add_parser("list", help="list the outbox").set_defaults(func=run_list)


def _contract(args):
    return resolve(args.contract, Path(args.cwd) if args.cwd else None).contract


def _failed(exc: Exception) -> int:
    print(f"lessons: {exc}", file=sys.stderr)
    return getattr(exc, "exit_code", 2)


def run_new(args) -> int:
    contract = _contract(args)
    try:
        path = lessons.new(
            contract, today=args.today or datetime.now(timezone.utc).date().isoformat(),
            catalog_id=args.catalog_id, cls=args.cls, modules=args.module, stage=args.stage,
            evidence=args.evidence, change_ids=args.change_id, kind=args.kind,
            symptom=args.symptom, tried=args.tried, result=args.result, proposed=args.proposed)
    except (lessons.LessonError, ValueError, OSError) as exc:
        return _failed(exc)
    if args.json:
        print(json.dumps({"file": str(path), "note": lessons.HUMAN_STEP}))
    else:
        print(f"wrote {path}")
        print(f"Run `lessons check` on it. {lessons.HUMAN_STEP}")
    return 0


def run_check(args) -> int:
    """Exit 1 when any lesson has a format problem or a scrub finding."""
    contract = _contract(args)
    base = Path(args.cwd) if args.cwd else Path.cwd()
    try:
        results = lessons.check(contract, base / args.file if args.file else None)
    except lessons.LessonError as exc:
        return _failed(exc)
    bad = any(r["problems"] or r["findings"] for r in results)
    if args.json:
        print(json.dumps({"ok": not bad, "lessons": results, "note": lessons.HUMAN_STEP}, indent=2))
    else:
        for result in results:
            state = "FAIL" if result["problems"] or result["findings"] else "ok"
            print(f"{state:<4} {result['file']}")
            for problem in result["problems"]:
                print(f"     format: {problem}")
            for found in result["findings"]:
                print(f"     line {found['line']}: {found['rule']}: {found['text']}")
        print(f"{len(results)} lessons checked. {lessons.HUMAN_STEP}")
    return 1 if bad else 0


def run_list(args) -> int:
    contract = _contract(args)
    try:
        rows = lessons.listing(contract)
    except lessons.LessonError as exc:
        return _failed(exc)
    if args.json:
        print(json.dumps({"lessons": rows}, indent=2, default=str))
    else:
        for row in rows:
            detail = row.get("error") or (
                f"{row.get('catalog_id')}  {row.get('date')}"
                + (f"  promoted as {row['promoted_as']}" if row.get("promoted_as") else ""))
            print(f"{Path(row['file']).name}  {detail}")
        print(f"{len(rows)} lessons in the outbox")
    return 0
