"""Command group ``market``: plan, check, families, report.

Exit codes: 0 ok, 1 findings or the units cap is used up, 2 usage or contract
error, 3 unavailable (no market capability is declared). Everything printed
passes through ``credentials.redact``.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from .. import collectors, credentials, market, market_joined, market_uses, runstore
from ..resolver import resolve


def register(subparsers) -> None:
    group = subparsers.add_parser("market", help="third-party market data: estimates only")
    commands = group.add_subparsers(dest="market_command", required=True)

    def add(name: str, func, text: str):
        command = commands.add_parser(name, help=text, allow_abbrev=False)
        command.set_defaults(func=_guarded(func))
        command.add_argument("--today", metavar="D", help="default: the UTC date")
        command.add_argument("--run-date", metavar="D", help="default: --today")
        return command

    command = add("plan", run_plan, "what one routine reads, in order, and the units left")
    command.add_argument("--routine", choices=market.ROUTINES, default="baseline")
    command = add("check", run_check, "judge the stored market readings")
    command.add_argument("--base", metavar="URL", help="the local copy that stands in for the site")
    command = add("families", run_families, "per page family: listed, indexed, ranked, linked, cited")
    command.add_argument("--base", metavar="URL", help="the local copy that stands in for the site")
    command = add("order", run_order, "URLs of equal priority, most linking domains first")
    command.add_argument("--urls", required=True, metavar="FILE", help="one URL per line")
    add("report", run_report, "one screen of estimates for a person")


def _say(text: str, stream=None) -> None:
    print(credentials.redact(text), file=stream or sys.stdout)


def _stop(args: argparse.Namespace, code: int, message: str) -> int:
    if args.json:
        _say(json.dumps({"ok": False, "code": code, "message": message}))
    _say(f"market: {message}", sys.stderr)
    return code


def _guarded(func):
    def run(args: argparse.Namespace) -> int:
        resolved = resolve(args.contract, Path(args.cwd) if args.cwd else None)
        if not market.declared(resolved.contract):
            return _stop(args, 3, "no market capability is declared in the contract")
        try:
            today = args.today or collectors.utc_today()
            run_date = date.fromisoformat(args.run_date or today).isoformat()
            return func(args, resolved, run_date)
        except (ValueError, runstore.RunStoreError) as exc:
            return _stop(args, 2, str(exc))
    return run


def run_plan(args, resolved, run_date: str) -> int:
    found = market.plan(resolved.contract, run_date, args.routine)
    spent = found["units_left"] == 0 and any(r["metered"] for r in found["reads"])
    if args.json:
        _say(json.dumps({"ok": not spent, **found}, indent=2))
        return 1 if spent else 0
    if not found["reads"]:
        _say("no unmetered market capability: the daily run reads nothing from the service"
             if args.routine == "daily" else
             f"no market capability for the {args.routine} routine: nothing to read")
        return 0
    _say(f"market plan ({args.routine}), run {run_date}; read in this order:")
    for number, step in enumerate(found["steps"], 1):
        note = f" [not read: {step['not_read']}]" if step["not_read"] else ""
        _say(f"{number}. {step['read']}{note}")
    if args.routine == "audit" and not found["steps"]:
        _say("nothing to read again: use the stored readings")
    for item in found["reads"]:
        last = f"last read {item['last_read']}" if item["last_read"] else "never read"
        if item["due"]:
            due = "due"
        elif args.routine != "audit":
            due = f"not due: read at most every {market.REFRESH_DAYS} days"
        elif item["metered"] and found["units_left"] == 0:
            due = "not due: no units left"
        else:
            due = f"not due: used as stored up to {market.FRESH_DAYS} days"
        _say(f"- {item['capability']}: access {item['access']}, "
             f"{'metered' if item['metered'] else 'unmetered'}, recipe "
             f"{item['recipe'] or 'none for this provider'}; {last}, {due}")
    _say(f"competitors: {', '.join(found['competitors']) or 'none named'}; at most "
         f"{found['rows_per_list']} rows in each list")
    for item in found["suggestions"]:
        shared = item["shared_keywords"]
        _say(f"suggested competitor (estimate, data {item['data_date']}): {item['host']}, shared "
             f"searches {shared if shared is not None else 'not read'}; the owner chooses")
    _say(market.units_line(resolved.contract, run_date))
    checks = found["ai_checks"]
    if checks["used"] is not None:
        _say(f"AI-visibility checks used: {checks['used']}"
             + (f", {checks['left']} left" if checks["left"] is not None else ", no limit known"))
    for hint in found["hints"]:
        _say(f"set-up still open: {hint}" + (f" ({found['setup']})" if found["setup"] else ""))
    if spent:
        _say("nothing left of the units cap: read nothing metered this month")
    return 1 if spent else 0


def run_check(args, resolved, run_date: str) -> int:
    found = market.check(resolved, run_date, base=args.base)
    failed = any(f["level"] in ("fail", "warn") for f in found["findings"])
    if args.json:
        _say(json.dumps(found, indent=2))
    else:
        for row in found["findings"]:
            _say(f"[{row['level']:<4}] {row['catalog_id'] or 'list'} ({row['state']}): {row['message']}")
        for note in found["notes"]:
            _say(f"note: {note}")
        counts = found["link_counts"]
        if counts["console"] is not None or counts["service_estimate"] is not None:
            _say(f"linking domains: console {counts['console'] if counts['console'] is not None else 'not read'}, "
                 f"data service estimate "
                 f"{counts['service_estimate'] if counts['service_estimate'] is not None else 'not read'}")
        _say(f"checks judged: {', '.join(found['checks_run']) or 'none'}")
        for name, used in found["readings_used"].items():
            parts = [f"{u['capability']} " + ("not read" if u["data_date"] is None else
                     f"of {u['data_date']} ({u['age_days']} days old)") for u in used]
            _say(f"readings of {name}: {'; '.join(parts)}")
        _say(f"saved {found['path']}")
    return 1 if failed else 0


def run_families(args, resolved, run_date: str) -> int:
    found = market.families(resolved, run_date, base=args.base)
    if args.json:
        _say(json.dumps(found, indent=2))
        return 0
    _say(f"page families, run {run_date} (listed: sitemaps; indexed: search console sample; "
         "the rest: estimates of the market data service)")
    for row in found["rows"]:
        _say(f"{row['family']}: {market_joined.row_text(row)}")
    if not found["rows"]:
        _say("the contract has no page families")
    if found["partial"]:
        _say("note: a row limit was hit, the counts of the service are partial")
    if found["listing_problem"]:
        _say(f"note: listed pages not read: {found['listing_problem']}")
    _say(f"saved {found['path']}")
    return 0


def run_order(args, resolved, run_date: str) -> int:
    path = (Path(args.cwd) if args.cwd else Path.cwd()) / args.urls
    try:
        urls = [s for s in (x.strip() for x in path.read_text(encoding="utf-8").splitlines())
                if s and not s.startswith("#")]
    except (OSError, UnicodeError) as exc:
        return _stop(args, 2, f"cannot read {args.urls}: {type(exc).__name__}")
    rows = market_uses.order_by_links(resolved.contract, run_date, urls)
    if args.json:
        _say(json.dumps({"run_date": run_date, "basis": "estimate", "rows": rows}, indent=2))
        return 0
    for row in rows:
        known = row["linking_domains"]
        _say(f"{row['url']}  linking domains "
             f"{'not read' if known is None else str(known) + ' (estimate)'}")
    return 0


def run_report(args, resolved, run_date: str) -> int:
    data, lines = market.report(resolved.contract, run_date)
    if args.json:
        _say(json.dumps(data, indent=2))
    else:
        for line in lines:
            _say(line)
    return 0
