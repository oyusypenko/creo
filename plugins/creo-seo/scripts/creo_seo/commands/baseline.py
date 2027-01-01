"""baseline: start, step, add-finding, collect, status, finish.

Without ``--today`` a command other than ``start`` works on today's baseline,
else on the newest one that is not finished. Exit codes: 0 ok, 1 refused,
2 usage or contract error.
"""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

from .. import baseline, runstore
from .. import path as journey
from ..resolver import resolve


def register(subparsers) -> None:
    group = subparsers.add_parser("baseline", help="the full first audit and its findings register")
    commands = group.add_subparsers(metavar="<step>", required=True)

    def add(name: str, function, text: str):
        command = commands.add_parser(name, help=text, allow_abbrev=False)
        command.add_argument("--today", metavar="YYYY-MM-DD", help="run date (default: UTC today)")
        command.set_defaults(func=_guard(function))
        return command

    command = add("start", run_start, "create the run and print what each step runs")
    command.add_argument("--unattended", action="store_true",
                         help="nobody answers this run; kept for the run once set")
    command = add("step", run_step, "record that a step is done, not read or skipped")
    command.add_argument("step", choices=baseline.STEP_NAMES)
    command.add_argument("--status", required=True, choices=("done", "not_read", "skipped"))
    command.add_argument("--reason")
    command = add("add-finding", run_add, "keep what was found by reading")
    command.add_argument("--step", required=True, choices=baseline.STEP_NAMES)
    command.add_argument("--kind", required=True, choices=baseline.KINDS)
    command.add_argument("--level", required=True, choices=baseline.LEVELS)
    command.add_argument("--message", required=True)
    command.add_argument("--evidence", required=True,
                         help="where it was seen: file and line, URL or reading file")
    command.add_argument("--family")
    command.add_argument("--catalog", metavar="ID")
    command.add_argument("--id", dest="identifier", metavar="ID")
    add("collect", run_collect, "build lists/findings.json")
    add("status", run_status, "steps, counts and what is pending")
    add("finish", run_finish, "stamp the baseline as finished; exit 1 while a step is pending")


def _guard(function):
    def run(args) -> int:
        resolved = resolve(args.contract, Path(args.cwd) if args.cwd else None)
        try:
            today = runstore.check_date(args.today or datetime.now(timezone.utc).date().isoformat())
            if function is not run_start and not args.today:
                contract = resolved.contract
                if runstore.load_json(contract, today, baseline.STATE_FILE) is None:
                    today = baseline.latest_open(contract, today) or today
                    print(f"baseline: run of {today}", file=sys.stderr)
            data, lines, code = function(args, resolved, today)
        except baseline.Refused as exc:
            print(f"baseline: {exc}", file=sys.stderr)
            return 1
        except (baseline.BaselineError, runstore.RunStoreError, OSError) as exc:
            print(f"baseline: {exc}", file=sys.stderr)
            return 2
        print(baseline.dump(data) if args.json else "\n".join(lines))
        return code
    return run


def _step_line(name: str, entry: dict) -> str:
    reason = f" ({entry['reason']})" if entry.get("reason") else ""
    return f"{name}: {entry['status']}{reason}"


def run_start(args, resolved, today):
    state = baseline.start(resolved, today, unattended=args.unattended)
    previous = state["previous_baseline"] or "none"
    lines = [f"{'re-audit' if state.get('kind') == 'recheck' else 'baseline'} {today}, "
             f"previous: {previous}"
             + (", unattended" if state["unattended"] else "")
             + (", already finished" if state.get("finished_at") else "")]
    if "read_only_start" in state:
        lines.append(state["read_only_start"])
    for name in baseline.STEP_NAMES:
        line = _step_line(name, state["steps"][name])
        if state["steps"][name]["status"] == "pending":
            line += f"  -> {baseline.commands(name, today, state.get('kind', 'first'))}"
        lines.append(line)
    found = journey.compute(resolved, today)
    lines += [journey.here(found), journey.next_line(found)]
    return state, lines, 0


def run_step(args, resolved, today):
    entry = baseline.set_step(resolved.contract, today, args.step, args.status, args.reason)
    return {"step": args.step, **entry}, [_step_line(args.step, entry)], 0


def run_add(args, resolved, today):
    row = baseline.add_finding(
        resolved.contract, today, step=args.step, kind=args.kind, level=args.level,
        message=args.message, evidence=args.evidence, family=args.family,
        catalog_id=args.catalog, identifier=args.identifier)
    return row, [f"added {row['id']}"], 0


def _count_lines(counts: dict) -> list[str]:
    return [f"{title.removeprefix('by_')}: "
            + (", ".join(f"{k} {v}" for k, v in sorted(values.items())) or "none")
            for title, values in counts.items()]


def run_collect(args, resolved, today):
    found = baseline.collect(resolved, today)
    new = sum(f["status"] == "new" for f in found["findings"])
    lines = [f"{len(found['findings'])} findings: {new} new, "
             f"{len(found['findings']) - new} persisting, {len(found['resolved'])} resolved, "
             f"{len(found.get('unverified', []))} not checked again",
             *_count_lines(found["counts"]),
             *([f"came back (reopened at finish): {', '.join(found['came_back'])}"]
               if found.get("came_back") else []),
             *([f"now passes, close with /creo-seo:baseline-ship-fixes: "
                f"{', '.join(found['now_passes'])}"] if found.get("now_passes") else []),
             f"saved {runstore.run_dir(resolved.contract, today) / baseline.REGISTER_FILE}"]
    return found, lines, 0


def run_status(args, resolved, today):
    found = baseline.status(resolved.contract, today)
    lines = [f"baseline {today}: "
             + (f"finished {found['finished_at']}" if found["finished_at"] else "open")]
    lines += [_step_line(n, found["steps"][n]) for n in baseline.STEP_NAMES]
    lines += _count_lines(found["counts"]) if found["counts"] else ["not collected yet"]
    lines.append(f"pending: {', '.join(found['pending']) or 'nothing'}")
    return found, lines, 0


def run_finish(args, resolved, today):
    state = baseline.finish(resolved, today)
    return state, [f"baseline {today} finished {state['finished_at']}"], 0
