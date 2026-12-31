"""Command group ``ops``: which routines are due, the routine block, the status."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from .. import actionplan, approvals, ledgers, ops, run_record, runstore
from .. import path as journey
from ..resolver import resolve


def _without_contract(args) -> bool:
    """Nothing to discover here (a named or broken contract is still an error)."""
    folder = (Path(args.cwd) if args.cwd else Path.cwd()) / ".creo"
    return not args.contract and not any((folder / n).is_file()
                                         for n in ("seo.toml", "pointer.toml"))


def guarded(function, contract_optional: bool = False):
    """Resolve the contract and the date, and map refusals to exit codes."""
    def run(args) -> int:
        try:
            today = runstore.check_date(args.today or datetime.now(timezone.utc).date().isoformat())
        except runstore.RunStoreError as exc:
            print(f"--today: {exc}", file=sys.stderr)
            return 2
        resolved = None
        if not (contract_optional and _without_contract(args)):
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


def add_command(commands, name: str, function, text: str, contract_optional: bool = False):
    command = commands.add_parser(name, help=text, allow_abbrev=False)
    command.add_argument("--today", metavar="YYYY-MM-DD", help="default: the UTC date")
    command.set_defaults(func=guarded(function, contract_optional))
    return command


def emit(args, document: dict, lines: list[str]) -> None:
    print(json.dumps(document, indent=2) if args.json else "\n".join(lines))


def register(subparsers) -> None:
    group = subparsers.add_parser("ops", help="the operating plan: routines and their dates")
    commands = group.add_subparsers(metavar="<command>", required=True)
    add_command(commands, "due", run_due, "which routines are due, and why")
    add_command(commands, "render", run_render, "rewrite the routine block of the plan file")
    add_command(commands, "status", run_status, "last run of each routine, phase, alarms")
    command = add_command(commands, "path", run_path,
                          "the seven stages and where the project stands", contract_optional=True)
    command.add_argument("--next", action="store_true", help="print only the next step")
    add_command(commands, "mark-strategy", run_mark_strategy,
                "mark the strategy the owner confirmed in the plan file")


def run_path(args, resolved, today: str) -> int:
    found = journey.compute(resolved, today)
    emit(args, journey.document(found),
         [journey.next_line(found)] if args.next else journey.text_lines(found))
    return 0


def run_mark_strategy(args, resolved, today: str) -> int:
    result = journey.mark_strategy(resolved, today)
    emit(args, result, [f"{'marked' if result['changed'] else 'unchanged'}: {result['path']}"])
    return 0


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
    found = journey.compute(resolved, today)
    result["path"] = {"current": found["current"], "operating": found["operating"],
                      "next": found["next"]}
    lines = [f"Paused: {result['paused']}"] if result["paused"] else []
    lines += [f"Last {name}: {day or 'never'}" for name, day in result["last"].items()]
    lines.append(f"Phase: {result['phase']}")
    lines.append(f"Action plan: {json.dumps(result['action_plan'])}")
    lines.append(f"Open alarms of the last row: {', '.join(result['open_alarms']) or 'none'}")
    lines.append(journey.summary(found))
    emit(args, result, lines)
    return 0
