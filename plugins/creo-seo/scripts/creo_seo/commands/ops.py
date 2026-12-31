"""Command group ``ops``: which routines are due, the routine block, the status."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from .. import actionplan, approvals, ledgers, ops, run_record, runstore
from ..resolver import resolve


def guarded(function):
    """Resolve the contract and the date, and map refusals to exit codes."""
    def run(args) -> int:
        try:
            today = runstore.check_date(args.today or datetime.now(timezone.utc).date().isoformat())
        except runstore.RunStoreError as exc:
            print(f"--today: {exc}", file=sys.stderr)
            return 2
        resolved = resolve(args.contract, Path(args.cwd) if args.cwd else None)
        try:
            return function(args, resolved, today)
        except (ops.OpsError, actionplan.ActionPlanError, ledgers.LedgerError,
                approvals.ApprovalsError) as exc:
            print(f"refused: {exc}", file=sys.stderr)
            return exc.code
        except (run_record.RecordError, runstore.RunStoreError) as exc:
            print(f"refused: {exc}", file=sys.stderr)
            return 1
    return run


def add_command(commands, name: str, function, text: str):
    command = commands.add_parser(name, help=text)
    command.add_argument("--today", metavar="YYYY-MM-DD", help="default: the UTC date")
    command.set_defaults(func=guarded(function))
    return command


def emit(args, document: dict, lines: list[str]) -> None:
    print(json.dumps(document, indent=2) if args.json else "\n".join(lines))


def register(subparsers) -> None:
    group = subparsers.add_parser("ops", help="the operating plan: routines and their dates")
    commands = group.add_subparsers(metavar="<command>", required=True)
    add_command(commands, "due", run_due, "which routines are due, and why")
    add_command(commands, "render", run_render, "rewrite the routine block of the plan file")
    add_command(commands, "status", run_status, "last run of each routine, phase, alarms")


def run_due(args, resolved, today: str) -> int:
    result = ops.due(resolved, today)
    if "paused" in result:
        lines = [f"Paused: {result['paused']}"]
    else:
        lines = [f"Due {r['routine']}: {r['reason']}" for r in result["due"]] or ["Nothing is due"]
        lines.append(f"Phase: {result['phase']}; next fix batch: {result['fix_batch']} item(s)")
    emit(args, result, lines)
    return 0


def run_render(args, resolved, today: str) -> int:
    result = ops.render(resolved, today)
    emit(args, result, [f"{'wrote' if result['changed'] else 'unchanged'}: {result['path']}"])
    return 0


def run_status(args, resolved, today: str) -> int:
    result = ops.status(resolved, today)
    lines = [f"Paused: {result['paused']}"] if result["paused"] else []
    lines += [f"Last {name}: {day or 'never'}" for name, day in result["last"].items()]
    lines.append(f"Phase: {result['phase']}")
    lines.append(f"Action plan: {json.dumps(result['action_plan'])}")
    lines.append(f"Open alarms of the last row: {', '.join(result['open_alarms']) or 'none'}")
    emit(args, result, lines)
    return 0
