"""Command group ``daily``: start, check, record, status. It watches and reports only."""

from __future__ import annotations

import sys
from pathlib import Path

from .. import daily, ledgers, market, market_uses, ports
from ..resolver import resolve
from .ops import add_command, emit


def register(subparsers) -> None:
    group = subparsers.add_parser("daily", help="the daily watch: it changes nothing on the site")
    commands = group.add_subparsers(metavar="<step>", required=True)
    command = add_command(commands, "start", _guard(run_start),
                          "pause check; creates the run folder and daily.json")
    command.add_argument("--unattended", action="store_true",
                         help="nobody answers this run; kept for the run date once set")
    command = add_command(commands, "check", _guard(run_check),
                          "run the watches; exit 1 when something needs attention")
    command.add_argument("--base", metavar="URL", help="for example repo.commands.local_url")
    command.add_argument("--updates-file", metavar="FILE",
                         help="a saved copy of the search status feed; no request is made for it")
    command = add_command(commands, "record", _guard(run_record_line),
                          "append this run's line to the daily ledger")
    command.add_argument("--note", metavar="TEXT")
    command.add_argument("--replace", action="store_true", help="record the date again")
    command = commands.add_parser("status", help="the last lines of the daily ledger")
    command.add_argument("--days", type=int, default=7, metavar="N")
    command.set_defaults(func=run_status)


def _guard(function):
    def run(args, resolved, today: str) -> int:
        try:
            return function(args, resolved, today)
        except daily.DailyRefused as exc:
            print(f"refused: {exc}", file=sys.stderr)
            return exc.code
    return run


def run_start(args, resolved, today: str) -> int:
    result = daily.start(resolved, today, unattended=args.unattended)
    if result["paused"]:
        lines = [f"Paused: {result['paused']}; nothing is checked"]
    else:
        lines = [f"Daily run {today}"]
        if "read_only_start" in result:
            lines.append(result["read_only_start"])
        if result["unattended"]:
            lines.append("Unattended: never pass --owner-said")
        lines += [f"{name}: {'will be checked' if c['will_check'] else 'not checked: ' + c['reason']}"
                  for name, c in result["checks"].items()]
        lines += ports.unread_lines(result["unread_ports"])
        if market.declared(resolved.contract):
            lines.append(market.units_line(resolved.contract, today))
            lines += [f"read {s['step']}: {s['read']}" for s in
                      market.plan(resolved.contract, today, "daily")["steps"]]
    emit(args, result, lines)
    return 0


def run_check(args, resolved, today: str) -> int:
    updates = None
    if args.updates_file:
        updates = Path(args.cwd or ".") / args.updates_file
    result = daily.check(resolved, today, base=args.base, updates_file=updates)
    if result["paused"]:
        lines = [f"Paused: {result['paused']}; nothing was requested"]
    else:
        lines = [f"{w['state']:<11} {name}" + (f": {w['reason']}" if w["reason"] else "")
                 for name, w in result["watches"].items()]
        lines += [f"[{f['level']}] {f['id']}: {f['message']}" for f in result["findings"]]
        line = market_uses.crawl_line(resolved.contract, today)
        lines += [line] if line else []
    emit(args, result, lines)
    return 1 if result["attention"] else 0


def run_record_line(args, resolved, today: str) -> int:
    line = daily.record(resolved, today, note=args.note, replace=args.replace)
    emit(args, line, [f"recorded {line['date']}: {line['state']}"])
    return 0


def run_status(args) -> int:
    resolved = resolve(args.contract, Path(args.cwd) if args.cwd else None)
    try:
        found = daily.status(resolved, args.days)
    except ledgers.LedgerError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return exc.code
    emit(args, {"lines": found},
         [f"{line['date']} {line['state']}: {', '.join(line['attention']) or 'nothing'}"
          for line in found] or ["no daily line yet"])
    return 0
