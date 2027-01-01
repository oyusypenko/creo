"""Command group ``fixes``: ship every accepted fix in one interactive, resumable run.

Exit codes: 0 ok, 1 refused, 2 usage or contract error, 3 unavailable.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from .. import actionplan, approvals, fixes, ledgers, runstore, verdict
from ..resolver import resolve
from .changes import _open_alarms


def register(subparsers) -> None:
    group = subparsers.add_parser("fixes", help="ship every accepted fix in one run (interactive)")
    commands = group.add_subparsers(metavar="<step>", required=True)

    def add(name: str, function, text: str):
        command = commands.add_parser(name, help=text, allow_abbrev=False)
        command.add_argument("--today", metavar="YYYY-MM-DD", help="default: the UTC date")
        command.set_defaults(func=lambda args: _run(function, args))
        return command

    def words(command, required=True):
        command.add_argument("--owner-said", required=required, metavar="TEXT",
                             help="the owner's own words, said in this session")

    def result(command, values):
        command.add_argument("--result", action="append", default=[], metavar="ID=STATE:TEXT",
                             help=f"one per item; {values}")

    command = add("start", run_start, "open the run, or go on with the open one")
    command.add_argument("--split", action="store_true", help="one pull request per batch")
    command.add_argument("--unattended", action="store_true", help="refused: never unattended")
    add("status", run_status, "where the run stands and what is next")
    command = add("verified-local", run_verified, "record the local check of the head commit")
    result(command, "passed, failed or live-only")
    command.add_argument("--verify", choices=("passed",), help="repo.commands.verify passed")
    command.add_argument("--browser", metavar="TEXT", help="what was looked at in a browser")
    command = add("take-out", run_take_out, "remove a failed item from its unmerged fix")
    command.add_argument("item")
    command.add_argument("--reason", required=True)
    command = add("approve-merge", run_approve,
                  "the owner's yes for this pull request and head commit; without "
                  "--owner-said: print what to ask")
    command.add_argument("--pr", required=True)
    command.add_argument("--checks", required=True, choices=fixes.CHECK_STATES)
    words(command, required=False)
    command = add("merge", run_merge, "run repo.commands.merge, or record a merge by hand")
    command.add_argument("--checks", choices=fixes.CHECK_STATES, help="as read just now")
    command.add_argument("--by-hand", action="store_true", help="the owner merged it")
    words(command, required=False)
    words(add("approve-release", run_approve_release, "the owner's yes for the release"))
    command = add("release", run_release, "run repo.commands.release, or record one by hand")
    command.add_argument("--by-hand", action="store_true", help="the owner released it")
    words(command, required=False)
    command = add("live", run_live, "confirm the deploy and record each item's live check")
    result(command, "passed, failed or waiting:YYYY-MM-DD")
    command.add_argument("--deployed", metavar="TEXT", help="how the deploy was confirmed")
    command = add("approve-consoles", run_consoles, "one yes for a shown list of console actions")
    command.add_argument("--action", action="append", required=True, metavar="ACTION=TARGET")
    words(command)
    command = add("recheck", run_recheck, "audit again what the fixes touched")
    command.add_argument("--plan", action="store_true", help="print the commands to run first")
    add("finish", run_finish, "close the run once everything is checked and reported")


def _run(function, args) -> int:
    resolved = resolve(args.contract, Path(args.cwd) if args.cwd else None)
    try:
        today = runstore.check_date(args.today or ledgers.today_utc())
        data, lines = function(args, resolved, today)
    except verdict.GateRefused as exc:
        return _fail(args, 1, str(exc))
    except (fixes.FixesError, actionplan.ActionPlanError, ledgers.LedgerError,
            approvals.ApprovalsError) as exc:
        return _fail(args, exc.code, str(exc))
    except (runstore.RunStoreError, verdict.ChangeError, OSError) as exc:
        return _fail(args, 2, str(exc))
    print(json.dumps(data, indent=2) if args.json else "\n".join(lines))
    return 0


def _fail(args, code: int, message: str) -> int:
    if args.json:
        print(json.dumps({"ok": False, "code": code, "reason": message}))
    print(f"fixes: {message}", file=sys.stderr)
    return code


def _plan_lines(found: dict) -> list[str]:
    lines = []
    for batch in found["batches"]:
        text = (f"batch {batch['batch'] or '-'} ({batch['family'] or 'site'}): "
                f"{', '.join(batch['items'])}")
        if batch["risky"]:
            text += f" [changes {', '.join(batch['risky'])}]"
        if batch["blocked"]:
            text += f" [blocked: {batch['blocked']}]"
        lines.append(text)
    for key, title in (("owner_items", "owner"), ("console_items", "console"),
                       ("in_work", "in work")):
        lines += [f"{title}: {i['id']} {i['title']} ({i['state']})" for i in found[key]]
    if found["not_accepted_again"]:
        lines.append("failed before this run, the owner accepts them again first: "
                     + ", ".join(found["not_accepted_again"]))
    lines += [f"stopped after two failures: {i}: {'; '.join(t)}"
              for i, t in found["stopped"].items()]
    return lines


def run_start(args, resolved, today):
    found = fixes.start(resolved, today, _open_alarms(resolved, today, []), split=args.split,
                        unattended=args.unattended)
    head = (f"fix run of {found['run_date']} {'resumed' if found['resumed'] else 'opened'}, "
            f"round {found['round']}" + (", one pull request per batch" if found["split"] else ""))
    lines = [head]
    if found["paused"]:
        lines.append("the routines are paused; this run is started by the owner and goes on")
    return found, lines + _plan_lines(found)


def run_status(args, resolved, today):
    found = fixes.status(resolved, today, _open_alarms(resolved, today, []))
    lines = [f"fix run of {found['run']}, round {found['round']}" if found["run"]
             else "no fix run is open"]
    lines += [f"{c['id']} ({c['family']}): {', '.join(c['items'])}"
              f"{' merged' if c['merged'] else ''}{' live ' + c['live'] if c['live'] else ''}"
              for c in found.get("changes", [])]
    return found, lines + _plan_lines(found) + [f"next: {found['next']}"]


def run_verified(args, resolved, today):
    found = fixes.verified_local(resolved, today, args.result, verify=args.verify,
                                 browser=args.browser)
    lines = [f"recorded for {found['branch']} at {found['commit'][:12]}"]
    lines += [f"{name}: {', '.join(found[key]) or 'none'}" for name, key in (
        ("passed", "passed"), ("only checkable live", "live_only"), ("failed", "failed"))]
    return found, lines


def run_take_out(args, resolved, today):
    found = fixes.take_out(resolved, today, args.item, args.reason)
    lines = [f"{args.item} taken out of {found['change']}; commit, then verify again"]
    if found["stopped"]:
        lines.append(f"{args.item} failed twice and stops here")
    return found, lines


def run_approve(args, resolved, today):
    if not args.owner_said:
        found = fixes.question(resolved, today, args.pr, args.checks)
        return found, [*found["lines"], "nothing is approved yet"]
    found = fixes.approve_merge(resolved, today, pr=args.pr, owner_said=args.owner_said,
                                checks=args.checks)
    return found, [f"approved: {found['pr']} at {found['commit'][:12]}; a new commit voids it"]


def run_merge(args, resolved, today):
    found = fixes.merge(resolved, today, checks=args.checks, by_hand=args.by_hand,
                        owner_said=args.owner_said)
    return found, [f"merged {found['commit'][:12]} ({found['by']}): "
                   f"{', '.join(found['changes'])}"]


def run_approve_release(args, resolved, today):
    found = fixes.approve_release(resolved, today, args.owner_said)
    return found, [f"release approved for {found['commit'][:12]}"]


def run_release(args, resolved, today):
    found = fixes.release(resolved, today, by_hand=args.by_hand, owner_said=args.owner_said)
    return found, [f"released {found['commit'][:12]} ({found['by']})"]


def run_live(args, resolved, today):
    found = fixes.live(resolved, today, args.result, deployed=args.deployed)
    lines = [f"{key}: {', '.join(found[key]) or 'none'}"
             for key in ("verified", "failed", "waiting")]
    lines += [f"stopped after two failures: {i}" for i in found["stopped"]]
    return found, lines


def run_consoles(args, resolved, today):
    found = fixes.approve_consoles(resolved, today, args.action, args.owner_said)
    lines = [f"approved: {a['action']} {a['target']} -> console do {a['action']} --target "
             f"{a['target']} --owner-said \"<the same words>\"" for a in found["approved"]]
    lines += [f"refused: {r['action']} {r['target']}: {r['reason']}" for r in found["refused"]]
    return found, lines


def run_recheck(args, resolved, today):
    if args.plan:
        state = fixes.active(resolved.contract)
        if state is None:
            raise fixes.FixesError("no fix run is open")
        found = {"commands": fixes.recheck_plan(resolved, state, today)}
        return found, found["commands"]
    found = fixes.recheck(resolved, today)
    lines = ["fixed and proved: " + (", ".join(found["proved"]) or "none")]
    lines += [f"not fixed or fixed wrongly: {r['id']}: {r['reason']}" for r in found["not_fixed"]]
    lines += [f"new{' (regression of this run)' if r['regression'] else ''}: {r['message']}"
              for r in found["new"]]
    if found["not_read_again"]:
        lines.append("checked live only, not read again: " + ", ".join(found["not_read_again"]))
    lines += [f"waiting for the search engines until {r['until']}: {r['id']}"
              for r in found["waiting"]]
    lines.append(f"round {found['round']}, rounds left: {found['rounds_left']}")
    return found, lines


def run_finish(args, resolved, today):
    found = fixes.finish(resolved, today)
    lines = [f"fix run of {found['run_date']} finished"]
    lines += [f"waiting for the search engines until {d}: {i}" for i, d in found["waiting"].items()]
    lines.append("still open: " + (", ".join(found["open"]) or "nothing"))
    return found, lines
