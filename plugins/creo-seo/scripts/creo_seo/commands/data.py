"""Command group ``data``: plan, pull, ingest, status, updates, exclude-days.

Exit codes: 0 ok, 1 refused or an invalid reading, 2 usage or contract error,
3 unavailable (not declared, dependency missing, agent-only route). Everything
printed passes through ``credentials.redact``.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, timedelta
from pathlib import Path

from .. import collectors, credentials, sources
from ..collectors import BadInput, Unavailable
from ..resolver import resolve

API_DAYS = 17      # covers the reporting lag and one full 7-day window
COMPARE_DAYS = 60  # covers the lag and 28 days against the 28 before
COMPARED = ("search_performance", "search_ai_performance", "bing_performance")
ADAPTER_DAYS = 7


def register(subparsers) -> None:
    group = subparsers.add_parser("data", help="collect and ingest readings")
    commands = group.add_subparsers(dest="data_command", required=True)

    def add(name: str, func, text: str):
        command = commands.add_parser(name, help=text, allow_abbrev=False)
        command.set_defaults(func=_guarded(func))
        return command

    add("plan", run_plan, "who reads each capability")
    pull = add("pull", run_pull, "read one capability by script, adapter or export file")
    pull.add_argument("capability")
    pull.add_argument("--from", dest="start", metavar="D")
    pull.add_argument("--to", dest="end", metavar="D")
    pull.add_argument("--file", action="append", default=[], help="export file (csv access)")
    pull.add_argument("--urls", metavar="FILE", help="URLs to sample for url_inspection")
    pull.add_argument("--search-type", default="web", choices=("web", "webMultimodal", "discover"))
    pull.add_argument("--hourly", action="store_true", help="hourly search data (API only)")
    ingest = add("ingest", run_ingest, "turn a browser-read record into a reading")
    ingest.add_argument("capability")
    ingest.add_argument("--file", required=True, help="the record, as JSON")
    for command in (pull, ingest):
        command.add_argument("--run-date", metavar="D", help="default: --today")
        command.add_argument("--variant", help="store as <capability>.<variant>")
        command.add_argument("--replace", action="store_true", help="overwrite a stored reading")
        command.add_argument("--today", metavar="D")
    status = add("status", run_status, "what was read in one run")
    status.add_argument("--run-date", metavar="D")
    status.add_argument("--today", metavar="D")
    updates = add("updates", run_updates, "ranking updates from the search status feed")
    updates.add_argument("--since", metavar="D")
    excluded = add("exclude-days", run_exclude, "list or add days of machine traffic")
    excluded.add_argument("--add", action="append", default=[], metavar="D")
    excluded.add_argument("--reason", default="")
    excluded.add_argument("--today", metavar="D")


def _say(text: str, stream=None) -> None:
    print(credentials.redact(text), file=stream or sys.stdout)


def _guarded(func):
    def run(args: argparse.Namespace) -> int:
        from ..runstore import RunStoreError
        try:
            return func(args)
        except Unavailable as exc:
            return _stop(args, 3, str(exc))
        except (BadInput, RunStoreError, credentials.CredentialError) as exc:
            return _stop(args, 2, str(exc))
    return run


def _stop(args: argparse.Namespace, code: int, message: str) -> int:
    if args.json:
        _say(json.dumps({"ok": False, "code": code, "message": message}))
    _say(f"data: {message}", sys.stderr)
    return code


def _resolved(args: argparse.Namespace):
    return resolve(args.contract, Path(args.cwd) if args.cwd else None)


def _date(text: str | None, default: str | None = None) -> date | None:
    value = text or default
    if value is None:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise BadInput(f"not a date (YYYY-MM-DD): {value}") from None


def _run_date(args: argparse.Namespace) -> tuple[str, str]:
    today = _date(args.today, collectors.utc_today()).isoformat()
    return _date(args.run_date, today).isoformat(), today


def run_plan(args: argparse.Namespace) -> int:
    entries = sources.plan(_resolved(args))
    if args.json:
        _say(json.dumps({"capabilities": entries}, indent=2))
        return 0
    for entry in entries:
        parts = [f"{entry['capability']}: {entry['access'] or 'not declared'}, "
                 f"reader {entry['reader']}"]
        if entry["recipe"]:
            parts.append(f"recipe {entry['recipe']}")
        parts += [f"{c['env']} {'set' if c['present'] else 'NOT set'}" for c in entry["credentials"]]
        _say("; ".join(parts))
    return 0


def _store(resolved, args, run_date: str, capability: str, env: dict) -> Path:
    from .. import runstore
    return runstore.save_reading(resolved.contract, run_date, capability, env,
                                 variant=args.variant, replace=True)


def _taken(resolved, args, run_date: str, capability: str) -> str | None:
    """Why a stored reading may not be overwritten. A failed read may be retried."""
    from .. import runstore
    stored = runstore.load_reading(resolved.contract, run_date, capability, args.variant)
    if stored is None or args.replace or stored.get("status") == "unavailable":
        return None
    name = capability + (f".{args.variant}" if args.variant else "")
    return f"a reading {name} already exists for {run_date}; use --variant NAME or --replace"


def _finish(resolved, args, run_date: str, env: dict) -> int:
    """Validate, redact, store and report one reading."""
    env = collectors.scrub(env)
    problems = collectors.validate_reading(env)
    if problems:
        detail = "; ".join(f"{p.path or '(root)'}: {p.message}" for p in problems[:8])
        return _stop(args, 1, f"the reading is invalid and was not saved: {detail}")
    path = _store(resolved, args, run_date, env["port"], env)
    failed = env["status"] == "unavailable"
    if args.json:
        _say(json.dumps({"ok": not failed, "path": str(path), "reading": env}, indent=2))
    else:
        _say(f"saved {path}")
        _say(f"status {env['status']}" + (f": {env['reason']}" if env.get("reason") else ""))
        _print_values(env)
    return 3 if failed else 0


def _print_values(env: dict) -> None:
    for column, record in (env.get("summary") or {}).items():
        shown = record["value"] if record["value"] is not None else record.get("reason", "")
        _say(f"  {column}: {shown} [{record['state']}]")
    for caveat in env.get("caveats") or []:
        _say(f"  note: {caveat}")


def run_pull(args: argparse.Namespace) -> int:
    resolved = _resolved(args)
    contract, capability = resolved.contract, args.capability
    if capability == "market_usage":
        if not contract.adapter(capability):
            return _stop(args, 3, "adapters.market_usage is not declared")
        access = "command"
    else:
        access = sources.declared_access(contract, capability)
    if access in ("browser", "mcp", "export"):
        sources.read(resolved, capability, start=date.min, end=date.min, run_date="", today="")
    run_date, today = _run_date(args)
    adapter = access in ("command", "stats", "csv")
    end = _date(args.end) or _date(run_date) - timedelta(days=1 if adapter else 0)
    compared = capability in COMPARED and not args.hourly
    length = ADAPTER_DAYS if adapter else COMPARE_DAYS if compared else API_DAYS
    start = _date(args.start) or end - timedelta(days=length - 1)
    if start > end:
        raise BadInput("--from is after --to")
    if args.hourly and not args.variant:
        args.variant = "hourly"
    elif args.search_type != "web" and not args.variant:
        args.variant = args.search_type
    taken = _taken(resolved, args, run_date, capability)
    if taken:
        return _stop(args, 1, taken)
    from .. import runstore
    from ..collectors import market
    folder = runstore.run_dir(contract, run_date)
    try:
        env = sources.read(resolved, capability, start=start, end=end, run_date=run_date,
                           today=today, files=args.file, urls_file=args.urls,
                           search_type=args.search_type, hourly=args.hourly, run_folder=folder,
                           since=_date(args.start))
    except (Unavailable, credentials.CredentialError) as exc:
        env = collectors.failed(capability, str(exc), access=access, source=f"data pull ({access})",
                                win=collectors.window(start, end))
        _say(f"data: {exc}", sys.stderr)
    except market.Refused as exc:
        return _stop(args, 1, f"refused, nothing stored: {exc}")
    if capability == "market_usage":
        args.replace = True
    return _finish(resolved, args, run_date, env)


def _load_record(path: str) -> object:
    def reject(name: str):
        raise ValueError(f"{name} is not valid JSON")
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"), parse_constant=reject)
    except (OSError, UnicodeError) as exc:
        raise BadInput(f"cannot read {path}: {type(exc).__name__}") from None
    except (ValueError, RecursionError):
        raise BadInput(f"{path} is not a JSON document") from None


def run_ingest(args: argparse.Namespace) -> int:
    from ..collectors import browser_read
    resolved = _resolved(args)
    capability = args.capability
    if capability not in collectors.COLUMNS:
        raise BadInput(f"unknown capability: {capability}")
    if capability == "edge_config":
        return _ingest_edge(args, resolved)
    if capability.startswith("market_"):
        return _ingest_market(args, resolved)
    access = (resolved.contract.source(capability) or {}).get("access")
    if access not in browser_read.ALLOWED_ACCESS:
        return _stop(args, 1, f"ingest refused: {capability} has declared access "
                              f"{access or 'nothing'}, not browser, mcp or csv")
    record = _load_record(args.file)
    browser_read.check_record(record, capability)
    run_date, _ = _run_date(args)
    taken = _taken(resolved, args, run_date, capability)
    if taken:
        return _stop(args, 1, taken)
    env = browser_read.to_reading(resolved, record, collectors.excluded_map(resolved.contract))
    env = collectors.scrub(env)
    problems = collectors.validate_reading(env)
    if problems:
        detail = "; ".join(f"{p.path}: {p.message}" for p in problems[:8])
        raise BadInput(f"the record's rows do not fit reference/readings.md: {detail}")
    path = _store(resolved, args, run_date, capability, env)
    if args.json:
        _say(json.dumps({"ok": True, "path": str(path), "reading": env}, indent=2))
    else:
        _say(f"saved {path}")
        _say(f"status {env['status']}" + (f": {env['reason']}" if env.get("reason") else ""))
        _print_values(env)
    return 0


def _ingest_edge(args: argparse.Namespace, resolved) -> int:
    """The edge record has its own shape; see collectors/edge_config.py."""
    from ..collectors import edge_config
    access = (resolved.contract.source(edge_config.CAPABILITY) or {}).get("access")
    if access not in edge_config.ALLOWED_ACCESS:
        return _stop(args, 1, f"ingest refused: edge_config has declared access "
                              f"{access or 'nothing'}, not mcp, browser or export")
    record = _load_record(args.file)
    unknown = edge_config.check_record(record)
    run_date, _ = _run_date(args)
    taken = _taken(resolved, args, run_date, edge_config.CAPABILITY)
    if taken:
        return _stop(args, 1, taken)
    return _finish(resolved, args, run_date, edge_config.to_reading(record, access, unknown))


def _ingest_market(args: argparse.Namespace, resolved) -> int:
    """The market record has its own shape and refusals; see collectors/market.py."""
    from ..collectors import market
    capability = args.capability
    if capability == market.USAGE:
        return _ingest_usage(args, resolved)
    access = (resolved.contract.source(capability) or {}).get("access")
    if access not in market.ALLOWED_ACCESS:
        return _stop(args, 1, f"ingest refused: {capability} has declared access "
                              f"{access or 'nothing'}, not mcp, export or browser")
    record = _load_record(args.file)
    try:
        market.check_record(resolved.contract, record, capability)
    except market.Refused as exc:
        return _stop(args, 1, f"ingest refused, nothing stored: {exc}")
    run_date, _ = _run_date(args)
    if capability == "market_serp" and not args.variant:
        args.variant = market.target_slug(record)
    taken = _taken(resolved, args, run_date, capability)
    if taken:
        return _stop(args, 1, taken)
    env = market.to_reading(record, capability, access, resolved.contract)
    return _finish(resolved, args, run_date, env)


def _ingest_usage(args: argparse.Namespace, resolved) -> int:
    """Usage is read first and last in a run, so a later record replaces the earlier one."""
    from ..collectors import market
    access = {(resolved.contract.source(c) or {}).get("access") for c in market.CAPABILITIES}
    access &= set(market.ALLOWED_ACCESS)
    if not access:
        return _stop(args, 1, "ingest refused: no market capability has access mcp, export or "
                              "browser")
    record = _load_record(args.file)
    try:
        market.check_usage(record)
    except market.Refused as exc:
        return _stop(args, 1, f"ingest refused, nothing stored: {exc}")
    run_date, _ = _run_date(args)
    args.replace = True
    method = record["method"] if record["method"] in market.ALLOWED_ACCESS else sorted(access)[0]
    return _finish(resolved, args, run_date, market.usage_reading(record, method))


def _state_of(env: dict) -> str:
    if env["status"] == "unavailable":
        return "not_read"
    if env.get("basis") == "estimate":
        return "estimated"
    states = sorted({record["state"] for record in (env.get("summary") or {}).values()})
    return "+".join(states) if states else "measured"


def run_status(args: argparse.Namespace) -> int:
    from .. import runstore
    resolved = _resolved(args)
    run_date, _ = _run_date(args)
    readings = runstore.list_readings(resolved.contract, run_date)
    entries = []
    for planned in sources.plan(resolved):
        capability = planned["capability"]
        found = {k: v for k, v in readings.items() if k.partition(".")[0] == capability}
        if planned["reader"] == "none" or (planned["reader"] == "built in" and not found):
            continue
        if not found:
            entries.append({"capability": capability, "reading": None, "read": False,
                            "state": "not_read", "data_date": None, "caveats": []})
        for name, env in found.items():
            entries.append({"capability": capability, "reading": name,
                            "read": env["status"] != "unavailable", "state": _state_of(env),
                            "data_date": env.get("data_through"),
                            "caveats": ([env["reason"]] if env.get("reason") else [])
                            + list(env.get("caveats") or [])})
    if args.json:
        _say(json.dumps({"run_date": run_date, "capabilities": entries}, indent=2))
        return 0
    _say(f"run {run_date}")
    for entry in entries:
        _say(f"{entry['reading'] or entry['capability']}: "
             f"{'read' if entry['read'] else 'NOT read'}, state {entry['state']}, "
             f"data date {entry['data_date'] or 'none'}")
        for caveat in entry["caveats"]:
            _say(f"  note: {caveat}")
    return 0


def run_updates(args: argparse.Namespace) -> int:
    from ..collectors import search_status
    resolved = _resolved(args)
    sources.declared_access(resolved.contract, "algorithm_updates")
    env = search_status.pull(resolved, _date(args.since))
    if args.json:
        _say(json.dumps(env, indent=2))
        return 0
    for row in env["rows"]:
        _say(f"{row['start']} to {row['end'] or 'open'}: {row['name']}")
    if not env["rows"]:
        _say("no ranking update in the feed for this period")
    return 0


def run_exclude(args: argparse.Namespace) -> int:
    resolved = _resolved(args)
    if args.add:
        today = _date(args.today, collectors.utc_today()).isoformat()
        entries = collectors.add_excluded(resolved.contract, args.add, args.reason, today)
    else:
        entries = collectors.load_excluded(resolved.contract)
    if args.json:
        _say(json.dumps({"days": entries}, indent=2))
        return 0
    for item in entries:
        _say(f"{item['date']}: {item['reason']}")
    if not entries:
        _say("no excluded days")
    return 0
