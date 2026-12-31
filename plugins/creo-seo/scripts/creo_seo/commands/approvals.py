"""Command group ``approvals``: may an external action run, and log that it did."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from .. import approvals, ledgers
from ..resolver import resolve


def register(subparsers) -> None:
    group = subparsers.add_parser("approvals", help="owner approvals and action caps")
    commands = group.add_subparsers(dest="approvals_command", required=True)
    check = commands.add_parser("check", help="may this action run now (writes nothing)")
    record = commands.add_parser("record", help="add an allowed action to the console-actions ledger")
    listing = commands.add_parser("list", help="approval records and their problems")
    for item in (check, record):
        item.add_argument("action")
        item.add_argument("--target", required=True)
        item.add_argument("--run-date", metavar="YYYY-MM-DD")
    for item in (check, record, listing):
        item.add_argument("--today", metavar="YYYY-MM-DD",
                          help=approvals.ACTION_DATE_HELP if item is record
                          else "default: the UTC date")
    record.add_argument("--result", required=True, help="for example ok or failed")
    record.add_argument("--approval", metavar="ID")
    record.add_argument("--note", default="")
    for item, func in ((check, _check), (record, _record), (listing, _list)):
        item.set_defaults(func=lambda args, func=func: _run(func, args))


def _run(func, args) -> int:
    resolved = resolve(args.contract, Path(args.cwd) if args.cwd else None)
    args.today = args.today or ledgers.today_utc()
    try:
        return func(resolved, args)
    except approvals.ApprovalRefused as exc:
        return _decision(args, exc.decision)
    except (approvals.ApprovalsError, ledgers.LedgerError) as exc:
        return _failed(args, exc.code, str(exc))
    except ValueError as exc:
        return _failed(args, 2, str(exc))


def _failed(args, code: int, message: str) -> int:
    if args.json:
        print(json.dumps({"ok": False, "code": code, "reason": message}))
    print(message, file=sys.stderr)
    return code


def _decision(args, decision) -> int:
    if args.json:
        print(json.dumps({"action": args.action, "target": args.target, **decision.as_dict()}))
    else:
        print(f"{'allowed' if decision.allowed else 'NOT allowed'}: {decision.reason}")
        for line in approvals.window_lines(args.action, decision.cap, decision.last_done,
                                           decision.allowed_again, args.today):
            print(line)
        for condition in decision.conditions:
            print(f"condition: {condition}")
    if not decision.allowed:
        print(decision.reason, file=sys.stderr)
    return decision.code


def _check(resolved, args) -> int:
    """Exit 0 allowed, 1 refused, 4 needs the owner's approval."""
    return _decision(args, approvals.decide(resolved, args.action, args.target,
                                            today=args.today, run_date=args.run_date))


def _record(resolved, args) -> int:
    approvals.real_date_or_refuse(args.today)
    now = datetime.now(timezone.utc).strftime("%H:%M:%SZ")
    entry = approvals.record(resolved, args.action, args.target, args.result,
                             approval_id=args.approval, run_date=args.run_date,
                             note=args.note, at=f"{args.today}T{now}")
    if args.json:
        print(json.dumps({"ok": True, "entry": entry}))
    else:
        print(f"recorded: {entry['action']} {entry['target']} ({entry['result']})")
    return 0


def _list(resolved, args) -> int:
    """Exit 1 when a record has a problem and therefore never matches."""
    records = approvals.load(resolved.contract)
    live = {r["id"] for action in approvals.ACTIONS
            for r in approvals.valid_for(records, action, args.today)}
    for item in records:
        item["valid"] = not item["problems"] and item.get("id") in live
    if args.json:
        print(json.dumps({"today": args.today, "approvals": records}, default=str))
    else:
        for item in records:
            state = "valid" if item["valid"] else "not valid"
            print(f"{item.get('id')} {item.get('action')}: {state}")
            for problem in item["problems"]:
                print(f"  {problem}")
        if not records:
            print("no approval records")
    return 1 if any(r["problems"] for r in records) else 0
