"""Command group ``changes``: open, update, withdraw, grade and count the changes ledger."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path

from .. import actionplan, ledgers, market_uses, verdict
from ..resolver import resolve


def _number(text: str) -> float:
    value = float(text)
    if not math.isfinite(value):
        raise argparse.ArgumentTypeError("expected a finite number")
    return int(value) if value.is_integer() else value


def register(subparsers) -> None:
    group = subparsers.add_parser("changes", help="changes with a prediction and a verdict")
    commands = group.add_subparsers(dest="changes_command", required=True)

    def command(name: str, func, text: str, *, today: bool = True):
        item = commands.add_parser(name, help=text)
        if today:
            item.add_argument("--today", metavar="YYYY-MM-DD", help="default: the UTC date")
        item.set_defaults(func=lambda args: _run(func, args))
        return item

    item = command("open", _open, "record a change before it ships")
    item.add_argument("--family", help="required for an experiment; omit for a site-wide fix")
    item.add_argument("--statement", required=True)
    item.add_argument("--class", dest="change_class", choices=verdict.CLASSES,
                      default="experiment", help="default: experiment")
    item.add_argument("--item", action="append", default=[], metavar="AP-N",
                      help="a fix only: an accepted action item (repeatable)")
    item.add_argument("--check", metavar="TEXT", help="a fix only: what proves it")
    item.add_argument("--metric", help="an experiment only, required")
    item.add_argument("--direction", choices=verdict.DIRECTIONS,
                      help="an experiment only, required")
    item.add_argument("--baseline", type=_number)
    item.add_argument("--low", type=_number)
    item.add_argument("--high", type=_number)
    item.add_argument("--grade-on", metavar="YYYY-MM-DD", help="default: the end of the hold")
    item.add_argument("--control", action="append", metavar="none|rest-of-family|URL",
                      help="untouched pages (repeat for several URLs)")
    item.add_argument("--control-baseline", type=_number)
    item.add_argument("--evidence", choices=verdict.EVIDENCE)
    item.add_argument("--pr")
    item.add_argument("--live", metavar="YYYY-MM-DD")
    item.add_argument("--addresses", metavar="ALARM", help="the open alarm this change addresses")
    item.add_argument("--open-alarm", action="append", default=[], metavar="ALARM",
                      help="an alarm that is open (added to those of the last run record row)")
    item.add_argument("--url", action="append", default=[], metavar="URL",
                      help="a page the change touches (repeatable)")
    item.add_argument("--affects", choices=("remove", "noindex", "redirect"),
                      help="what happens to the pages (all of the family without --url)")
    item.add_argument("--redirect-plan", metavar="TEXT",
                      help="required when such pages have links, rankings or AI citations")

    item = command("grade", _grade, "append the verdict of one change")
    item.add_argument("change_id")
    value = item.add_mutually_exclusive_group()
    value.add_argument("--observed", type=_number)
    value.add_argument("--not-read", action="store_true", help="the number could not be read")
    value.add_argument("--passed", dest="passed", action="store_const", const=True)
    value.add_argument("--failed", dest="passed", action="store_const", const=False)
    item.add_argument("--control-observed", type=_number)
    item.add_argument("--swing", type=_number, help="the family's normal weekly swing")
    item.add_argument("--confounder", action="append", default=[], metavar="TEXT")
    item.add_argument("--update-ended", metavar="YYYY-MM-DD",
                      help="end of an algorithm update in the window")
    item.add_argument("--note", metavar="TEXT",
                      help="kept on the change; required with --passed on a fix (what was "
                           "checked); the reason of a failed fix's items")

    item = command("update", _update, "record the pull request, the live date or a note")
    item.add_argument("change_id")
    item.add_argument("--pr", metavar="REF")
    item.add_argument("--live", metavar="YYYY-MM-DD", help="restarts the hold from this day")
    item.add_argument("--note", metavar="TEXT")

    item = command("withdraw", _withdraw, "drop a change that has no verdict")
    item.add_argument("change_id")
    item.add_argument("--reason", required=True, metavar="TEXT")

    item = command("decide", _decide, "record the owner's decision; lifts an owner stop")
    item.add_argument("--family", required=True)
    item.add_argument("--note", required=True, help="what the owner decided")

    command("due", _due, "changes waiting for a verdict")
    command("list", _list, "the current line of every change", today=False)
    command("summary", _summary, "judged changes by evidence level and verdict", today=False)
    item = command("swing", _swing, "normal weekly swing of a series", today=False)
    source = item.add_mutually_exclusive_group(required=True)
    source.add_argument("--values", metavar="N,N,...", help="weekly values, oldest first")
    source.add_argument("--column", help="a column of the run record")

    command("gate", _gate, "may a change be opened today").add_argument("--family")
    gate = commands.choices["gate"]
    gate.add_argument("--class", dest="change_class", choices=verdict.CLASSES,
                      default="experiment")
    gate.add_argument("--addresses", metavar="ALARM")
    gate.add_argument("--open-alarm", action="append", default=[], metavar="ALARM")


def _run(func, args) -> int:
    """Turn refusals and broken input into the documented exit codes."""
    resolved = resolve(args.contract, Path(args.cwd) if args.cwd else None)
    if hasattr(args, "today"):
        args.today = args.today or ledgers.today_utc()
    try:
        return func(resolved, args)
    except verdict.GateRefused as exc:
        return _failed(args, exc.code, exc.reasons)
    except (ledgers.LedgerError, actionplan.ActionPlanError) as exc:
        return _failed(args, exc.code, [str(exc)])
    except ValueError as exc:  # ChangeError, or a run record or run store that is unusable
        return _failed(args, 2, [str(exc)])


def _failed(args, code: int, reasons: list[str]) -> int:
    if args.json:
        print(json.dumps({"ok": False, "code": code, "reasons": reasons}))
    for reason in reasons:
        print(reason, file=sys.stderr)
    return code


def _show(args, data: dict, lines: list[str]) -> None:
    if args.json:
        print(json.dumps(data))
    else:
        print("\n".join(lines))


def _line(change: dict) -> str:
    state = change.get("verdict")
    if verdict.is_withdrawn(change):
        state = f"withdrawn ({change.get('withdrawn_reason')})"
    elif state is None:
        state = f"{verdict.state_of(change)}, open, grade on {change.get('grade_on')}"
    text = (f"{change['id']} {change.get('family')} [{verdict.class_of(change)}]: {state} - "
            f"{change.get('statement')}")
    if verdict.is_fix(change):
        text += f" (items {', '.join(change.get('items', []))})"
    return text


def _run_record(contract) -> list[dict]:
    """Rows of the run record; none when it is not mapped, absent or not readable yet."""
    path = contract.role_path("run_record")
    if path is None or not path.is_file():
        return []
    try:
        from .. import run_record
    except ImportError:
        return []
    return run_record.read(path)


def _open_alarms(resolved, today: str, named: list[str]) -> list[str]:
    """Alarms named on the command line plus the recorded ones.

    Recorded means this run's ``checks/alarms.json`` when it exists, otherwise
    the ``alarms`` cell of the last run record row.
    """
    saved = None
    if resolved.contract.role_path("runs_dir") is not None:
        try:
            from .. import runstore
            saved = runstore.load_json(resolved.contract, today, "checks/alarms.json")
        except ImportError:
            pass
    if saved is not None:
        recorded = list(saved.get("open", []))
    else:
        rows = _run_record(resolved.contract)
        cell = (rows[-1].get("alarms") or "") if rows else ""
        recorded = [w for w in re.split(r"[;,\s]+", cell) if w and w != "none"]
    return list(dict.fromkeys([*named, *recorded]))


EXPERIMENT_ONLY = ("metric", "direction", "baseline", "low", "high", "grade_on", "control",
                   "control_baseline", "evidence")


def _flags(names) -> str:
    return ", ".join("--" + name.replace("_", "-") for name in names)


def _open_fix(resolved, args, value: list[str], noted: dict) -> int:
    extra = [name for name in EXPERIMENT_ONLY if getattr(args, name) is not None]
    if extra:
        raise verdict.ChangeError(f"a fix has no prediction: drop {_flags(extra)}")
    record = verdict.open_fix(
        resolved, family=args.family, statement=args.statement, check=args.check,
        items=args.item, today=args.today, pr=args.pr, live=args.live, addresses=args.addresses,
        open_alarms=_open_alarms(resolved, args.today, args.open_alarm), noted=noted)
    _show(args, {"ok": True, "change": record, "link_value": value}, [_line(record), *value])
    return 0


def _link_value(resolved, args) -> list[str]:
    """Print what the touched pages are worth; refuse to lose it without a plan."""
    if not (args.url or args.affects):
        return []
    families = None if args.url else [args.family] if args.family else None
    found = market_uses.link_value(resolved.contract, args.today, args.url or None, families)
    lines = market_uses.value_lines(found)
    if args.affects and found["pages"] and not (args.redirect_plan or "").strip():
        raise verdict.GateRefused(
            [f"--redirect-plan TEXT is required to {args.affects} pages that have value", *lines])
    return lines


def _open(resolved, args) -> int:
    value = _link_value(resolved, args)
    extra = {key: given for key, given in (("affects", args.affects),
                                           ("redirect_plan", args.redirect_plan)) if given}
    if args.change_class == "fix":
        return _open_fix(resolved, args, value, extra)
    if args.item or args.check is not None:
        raise verdict.ChangeError("--item and --check belong to --class fix")
    missing = [name for name in ("family", "metric", "direction") if getattr(args, name) is None]
    if missing:
        raise verdict.ChangeError(f"an experiment needs {_flags(missing)}")
    control = args.control or ["none"]
    record = verdict.open_change(
        resolved, family=args.family, statement=args.statement, metric=args.metric,
        baseline=args.baseline, direction=args.direction, grade_on=args.grade_on,
        today=args.today, low=args.low, high=args.high,
        control=control[0] if control[0] in ("none", "rest-of-family") else control,
        control_baseline=args.control_baseline, evidence=args.evidence, pr=args.pr,
        live=args.live, addresses=args.addresses,
        open_alarms=_open_alarms(resolved, args.today, args.open_alarm), noted=extra)
    _show(args, {"ok": True, "change": record, "link_value": value}, [_line(record), *value])
    return 0


def _update(resolved, args) -> int:
    record = verdict.update_change(resolved, args.change_id, today=args.today, pr=args.pr,
                                   live=args.live, note=args.note)
    _show(args, {"ok": True, "change": record}, [_line(record)])
    return 0


def _withdraw(resolved, args) -> int:
    record = verdict.withdraw_change(resolved, args.change_id, reason=args.reason,
                                     today=args.today)
    _show(args, {"ok": True, "change": record}, [_line(record)])
    return 0


def _decide(resolved, args) -> int:
    written = verdict.decide(resolved, family=args.family, note=args.note, today=args.today)
    _show(args, {"ok": True, "changes": written},
          [f"decision recorded on {c['id']} for family {args.family}" for c in written])
    return 0


def _grade(resolved, args) -> int:
    change = ledgers.current(ledgers.path(resolved.contract, "changes")).get(args.change_id)
    if (change and change.get("evidence") != "check"
            and args.observed is None and not args.not_read):
        raise verdict.ChangeError("give --observed N, or --not-read when there is no number")
    record = verdict.grade(
        resolved, args.change_id, today=args.today, observed=args.observed,
        control_observed=args.control_observed, swing_value=args.swing, passed=args.passed,
        confounders=args.confounder, update_ended=args.update_ended, note=args.note)
    context = market_uses.context_lines(resolved.contract, args.today)
    _show(args, {"ok": True, "change": record, "context": context}, [_line(record), *context])
    return 0


def _due(resolved, args) -> int:
    found = verdict.due(resolved, args.today)
    _show(args, {"today": args.today, "due": found},
          [_line(c) for c in found] or ["no change is due"])
    return 0


def _list(resolved, args) -> int:
    found = [{**c, "class": verdict.class_of(c), "change_state": verdict.state_of(c)}
             for c in verdict.changes(resolved)]
    _show(args, {"changes": found}, [_line(c) for c in found] or ["no changes"])
    return 0


def _summary(resolved, args) -> int:
    data = verdict.summary(resolved)
    lines = [f"{data['judged']} judged"]
    for level, counts in data["by_evidence"].items():
        lines.append(f"{level}: " + ", ".join(f"{k} {v}" for k, v in counts.items()))
    if "fixes" in data:
        lines.append("fixes: " + ", ".join(f"{k} {v}" for k, v in data["fixes"].items()))
    _show(args, data, lines)
    return 0


def _series(cells) -> list[float]:
    """Numbers only: an empty cell is a missing week, never a zero."""
    try:
        values = [float(c) for c in cells if str(c).strip()]
    except ValueError:
        raise verdict.ChangeError("swing: expected numbers") from None
    if not all(math.isfinite(v) for v in values):
        raise verdict.ChangeError("swing: expected finite numbers")
    return values


def _swing(resolved, args) -> int:
    if args.values is not None:
        values = _series(args.values.split(","))
    else:
        rows = _run_record(resolved.contract)
        if not rows or args.column not in rows[0]:
            raise verdict.ChangeError(f"swing: the run record has no column {args.column!r}")
        values = _series(row[args.column] or "" for row in rows)
    found = verdict.swing(values)
    _show(args, {"swing": found, "values": len(values)},
          [f"swing: {found if found is not None else 'unknown'} ({len(values)} values)"])
    return 0


def _gate(resolved, args) -> int:
    """Exit 0 when a change is allowed, 1 when not."""
    data = verdict.gate(resolved, today=args.today, family=args.family,
                        open_alarms=_open_alarms(resolved, args.today, args.open_alarm),
                        addresses=args.addresses, change_class=args.change_class)
    refused = verdict.weekly_gate_reasons(resolved, args.today, args.family,
                                          change_class=args.change_class)
    if refused:
        data.update(change_allowed=False, reasons=data["reasons"] + refused,
                    run_state="paused" if data["run_state"] == "paused" else "measure_only")
    data["due"] = [c["id"] for c in data["due"]]
    _show(args, data, [f"{data['run_state']}: change "
                       f"{'allowed' if data['change_allowed'] else 'refused'}", *data["reasons"]])
    return 0 if data["change_allowed"] else 1
