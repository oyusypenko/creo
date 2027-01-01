"""weekly: start, adapters, alarms, gate, record, finish, status."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from .. import actionplan, ledgers, market_uses, ports, run_record, runstore, verdict, weekly
from .. import path as journey
from ..envelope import VALUE_STATES
from ..resolver import resolve


def register(subparsers) -> None:
    group = subparsers.add_parser("weekly", help="the script side of the weekly run")
    commands = group.add_subparsers(metavar="<step>")

    def add(name: str, function, help_text: str):
        command = commands.add_parser(name, help=help_text)
        command.add_argument("--today", metavar="YYYY-MM-DD", help="run date (default: UTC today)")
        command.set_defaults(func=_guard(function))
        return command

    command = add("start", run_start, "doctor, pause and repeat checks; writes plan.json")
    command.add_argument("--unattended", action="store_true",
                         help="nobody answers this run: no session permission (--owner-said) is "
                              "taken for it; kept for the run date once set")
    add("adapters", run_adapters, "store the live_check and family_counts readings")
    add("alarms", run_alarms, "evaluate the alarms from the stored readings")
    command = add("gate", run_gate, "may the change phase run?")
    command.add_argument("--family", help="the family the change would touch")
    command.add_argument("--class", dest="change_class", choices=verdict.CLASSES,
                         default="experiment", help="default: experiment")
    command.add_argument("--addresses", metavar="ALARM", help="the open alarm the change addresses")
    command.add_argument("--metric", metavar="COLUMN", help="refuse when this baseline was not read")
    command.add_argument("--previous-request-open", action="store_true",
                         help="the previous run's pull or landing request is still unreviewed")
    command.add_argument("--updates-file", metavar="FILE",
                         help="output of data updates --json, for the recovery stop")
    command.add_argument("--reset", action="store_true",
                         help="forget the inputs an earlier gate call of this run recorded")
    command = add("record", run_record_row, "build, check and append this run's row")
    command.add_argument("--set", action="append", default=[], dest="sets",
                         metavar="column=value[:state[:reason]]")
    command.add_argument("--state", choices=run_record.RUN_STATES, help="run_state of the row")
    command.add_argument("--dry-run", action="store_true", help="print the row, write nothing")
    add("finish", run_finish, "check that the run is complete")
    add("status", run_status, "where this run stands")


def _guard(function):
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
        except weekly.Stopped as exc:
            _emit(args, {"error": str(exc),
                         "failed": [{"id": c.id, "message": c.message, "detail": c.detail}
                                    for c in exc.failed]},
                  [str(exc)] + [f"[fail] {c.id}: {c.message}" for c in exc.failed])
            return 1
        except (run_record.RecordError, runstore.RunStoreError) as exc:
            print(f"refused: {exc}", file=sys.stderr)
            return 1
        except ImportError as exc:
            print(f"unavailable: an engine module is missing: {exc}", file=sys.stderr)
            return 3
    return run


def _emit(args, document: dict, lines: list[str]) -> None:
    print(json.dumps(document, indent=2) if args.json else "\n".join(lines))


def _parse_sets(items: list[str]) -> dict:
    """``column=value[:state[:reason]]``; a colon in a value is kept unless a state follows."""
    overrides = {}
    for item in items:
        column, equals, rest = item.partition("=")
        if not equals or not column:
            raise ValueError(f"--set {item!r}: expected column=value[:state[:reason]]")
        parts = rest.split(":")
        at = next((i for i in range(1, len(parts)) if parts[i] in VALUE_STATES), None)
        if at is None:
            record = {"value": rest, "state": "measured"}
        else:
            record = {"value": ":".join(parts[:at]), "state": parts[at]}
            if parts[at + 1:]:
                record["reason"] = ":".join(parts[at + 1:])
        if record["state"] == "not_read" and not record.get("reason"):
            raise ValueError(f"--set {item!r}: state not_read needs a reason")
        if record["state"] in ("not_read", "unavailable") and record["value"]:
            raise ValueError(f"--set {item!r}: no value is written for state {record['state']}")
        overrides[column] = record
    return overrides


def run_start(args, resolved, today: str) -> int:
    plan = weekly.start(resolved, today, unattended=args.unattended)
    lines = [f"Run {today}: {plan['run_state']}"]
    if "read_only_start" in plan:
        lines.append(plan["read_only_start"])
    if plan["unattended"]:
        lines.append("Unattended: --owner-said is refused for this run")
    if plan.get("open_fixes"):
        lines.append(plan["open_fixes"])
    if plan["paused_reason"]:
        lines += [f"Paused: {plan['paused_reason']}",
                  "Only: weekly record --state paused"]
    if plan["repeat"]:
        lines.append("Repeat: a row for this date exists; no second row will be written")
    if plan["late_by_days"]:
        lines.append(f"Late by {plan['late_by_days']} days (previous run {plan['previous_run']})")
    for change in plan["due"]:
        lines.append(f"Due for a verdict: {change.get('id')} ({change.get('family')})")
    if plan["due"]:
        lines += market_uses.context_lines(resolved.contract, today)
    lines += [f"Read {e['capability']} [{e['how']}]: {e['use']}" for e in plan["readings"]]
    lines.append(f"Not declared: {', '.join(plan['not_declared']) or 'none'}")
    lines += ports.unread_lines(plan["unread_ports"])
    lines += [f"Warning: {w}" for w in plan["warnings"]]
    lines.append(f"Report file: {plan['report']}")
    found = journey.compute(resolved, today)
    lines += [journey.here(found), journey.next_line(found)]
    _emit(args, plan, lines)
    return 0


def run_adapters(args, resolved, today: str) -> int:
    """Exit 3 when an adapter is unavailable."""
    done = weekly.pull_adapters(resolved, today)
    lines = [f"{d['port']}: {d['status']}" + (f" ({d['reason']})" if d["reason"] else "")
             for d in done] or ["Nothing to read (paused, or no such adapter)"]
    _emit(args, {"run_date": today, "readings": done}, lines)
    return 3 if any(d["status"] == "unavailable" for d in done) else 0


def run_alarms(args, resolved, today: str) -> int:
    """Exit 1 when an alarm is open."""
    document = weekly.check_alarms(resolved, today)
    lines = ["Paused: nothing is read"] if document["paused"] else [
        f"[{r['state']:<7}] {r['id']}: {r['detail']}" for r in document["alarms"]]
    if document["open"]:
        lines.append(f"Open: {', '.join(document['open'])}")
    _emit(args, document, lines)
    return 1 if document["open"] else 0


def run_gate(args, resolved, today: str) -> int:
    """Exit 1 when the change phase may not run."""
    try:
        updates = _read_updates(args.updates_file)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 2
    answer = weekly.gate(resolved, today, family=args.family, addresses=args.addresses,
                         metric=args.metric, previous_request_open=args.previous_request_open,
                         updates=updates, reset=args.reset, change_class=args.change_class)
    allowed = answer["change_allowed"]
    phase = "Fix batch" if args.change_class == "fix" else "Change phase"
    lines = [f"{phase}: {'may run' if allowed else 'stopped'} (run_state {answer['run_state']})"]
    lines += [f"  {reason}" for reason in answer.get("reasons", [])]
    held = answer.get("families_on_hold") or {}
    lines += [f"  on hold: {family}: {until}" for family, until in held.items()]
    recovery = answer.get("recovery") or {}
    if recovery.get("state") in ("not_evaluated", "stopped", "clear"):
        lines.append(f"  recovery stop: {recovery['state']}: {recovery['detail']}")
    for name, entry in (answer.get("families") or {}).items():
        if not entry["change_allowed"] or entry["stopped_metrics"]:
            text = "; ".join(entry["reasons"]) or \
                "the same fix failed twice for " + ", ".join(entry["stopped_metrics"])
            lines.append(f"  family {name}: {text}")
    _emit(args, answer, lines)
    return 0 if allowed else 1


def _read_updates(path: str | None) -> list[dict] | None:
    """The rows of ``data updates --json``; None when not given or the feed was unavailable."""
    if path is None:
        return None
    try:
        document = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"--updates-file: cannot read {path}: {type(exc).__name__}") from None
    if isinstance(document, dict) and (document.get("ok") is False
                                       or document.get("status") == "unavailable"):
        return None
    rows = document.get("rows") if isinstance(document, dict) else None
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise ValueError("--updates-file: expected the JSON printed by data updates --json")
    return rows


def _fix_line(batch: dict | None) -> str:
    if not batch:
        return "fix batch: none"
    return (f"fix batch: {batch['id']} {batch['family']} ({batch['state']}), "
            f"items {', '.join(batch['items'])}")


def run_record_row(args, resolved, today: str) -> int:
    try:
        overrides = _parse_sets(args.sets)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 2
    result = weekly.record(resolved, today, overrides=overrides, state=args.state,
                           dry_run=args.dry_run)
    lines = [f"{column} = {value}" for column, value in result["row"].items() if value]
    lines.append(_fix_line(result["fix_batch"]))
    if result["refused"]:
        lines += ["Refused:"] + [f"  {line}" for line in result["refused"]]
    else:
        lines.append(f"Row {'appended to' if result['written'] else 'not written (dry run):'} "
                     f"{result['path']}")
    _emit(args, result, lines)
    return 1 if result["refused"] else 0


def run_finish(args, resolved, today: str) -> int:
    problems = weekly.finish(resolved, today)
    _emit(args, {"run_date": today, "finished": not problems, "problems": problems},
          problems or [f"Run {today} is complete"])
    return 1 if problems else 0


def run_status(args, resolved, today: str) -> int:
    document = weekly.status(resolved, today)
    _emit(args, document, [_fix_line(value) if key == "fix_batch" else f"{key}: {value}"
                           for key, value in document.items()])
    return 0
