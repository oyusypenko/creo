"""Command group ``research``: query-map, trends, vitals.

Exit codes: 0 ok, 2 usage or contract error, 3 unavailable (source not
declared, export file or key missing, nothing to read). Everything printed
passes through ``credentials.redact``.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, timedelta
from pathlib import Path

from .. import collectors, credentials, market_uses, runstore, sources
from ..collectors import BadInput, Unavailable, exports, gsc
from ..research import query_map, trends, vitals
from ..resolver import resolve

LAG_DAYS = 3
RAW_FILE = "lists/query-map.raw.json"
MAP_FILE = "lists/query-map.json"


def _positive(text: str) -> int:
    number = int(text)
    if number < 1:
        raise argparse.ArgumentTypeError("expected 1 or more")
    return number


def register(subparsers) -> None:
    group = subparsers.add_parser("research", help="query map, weekly trends, field vitals")
    commands = group.add_subparsers(dest="research_command", required=True)

    def add(name: str, func, text: str):
        command = commands.add_parser(name, help=text, allow_abbrev=False)
        command.set_defaults(func=_guarded(func))
        command.add_argument("--today", metavar="D", help="default: the UTC date")
        command.add_argument("--run-date", metavar="D", help="default: --today")
        return command

    item = add("query-map", run_query_map, "queries by landing page and family")
    item.add_argument("--from", dest="start", metavar="D", help="API access only")
    item.add_argument("--to", dest="end", metavar="D", help="API access only")
    item.add_argument("--min-impressions", type=_positive,
                      default=query_map.DEFAULT_MIN_IMPRESSIONS)
    item.add_argument("--exclude", action="append", default=[], metavar="REGEX",
                      help="drop matching queries from the map (the raw file keeps them)")
    item.add_argument("--file", action="append", default=[], help="export file (.csv or .zip)")

    item = add("trends", run_trends, "complete weeks of clicks and impressions")
    item.add_argument("--weeks", type=_positive, default=12)
    item.add_argument("--capability", default="search_performance", choices=sorted(trends.RECORD))

    item = add("vitals", run_vitals, "Core Web Vitals field data for some URLs")
    item.add_argument("urls", nargs="+", metavar="URL")
    item.add_argument("--strategy", default="mobile", choices=sorted(vitals.FORM_FACTORS))


def _guarded(func):
    def run(args: argparse.Namespace) -> int:
        try:
            return func(args)
        except Unavailable as exc:
            return _stop(args, 3, str(exc))
        except (BadInput, runstore.RunStoreError, credentials.CredentialError) as exc:
            return _stop(args, 2, str(exc))
    return run


def _say(text: str, stream=None) -> None:
    print(credentials.redact(text), file=stream or sys.stdout)


def _stop(args: argparse.Namespace, code: int, message: str) -> int:
    if args.json:
        _say(json.dumps({"ok": False, "code": code, "message": message}))
    _say(f"research: {message}", sys.stderr)
    return code


def _date(text: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise BadInput(f"not a date (YYYY-MM-DD): {text}") from None


def _setup(args: argparse.Namespace):
    resolved = resolve(args.contract, Path(args.cwd) if args.cwd else None)
    today = _date(args.today or collectors.utc_today())
    return resolved.contract, today, _date(args.run_date or today.isoformat()).isoformat()


def _finish(args, contract, run_date: str, name: str, env: dict, lines: list[str]) -> int:
    env = collectors.scrub(env)
    path = runstore.save_json(contract, run_date, name, env)
    failed = env["status"] == "unavailable"
    if args.json:
        _say(json.dumps({"ok": not failed, "path": str(path), "result": env}, indent=2))
    else:
        _say(f"saved {path}")
        _say(f"status {env['status']}" + (f": {env['reason']}" if env.get("reason") else ""))
        for line in lines + [f"note: {c}" for c in env["caveats"]]:
            _say(line)
    return 3 if failed else 0


def _stored_queries(contract, run_date: str):
    """The fullest query list among the readings of the last 35 days."""
    from .. import market
    from ..analyze import windows
    oldest = (date.fromisoformat(run_date) - timedelta(days=market.FRESH_DAYS)).isoformat()

    def count(reading) -> int:
        return sum(r.get("breakdown") == "query" for r in reading.rows)

    found = [r for r in windows.load(contract, "search_performance", run_date)
             if r.run_date >= oldest and count(r)]
    return max(found, key=count, default=None)


def _export_help(contract, run_date: str) -> str:
    folder = runstore.run_dir(contract, run_date) / "exports"
    return ("in Search Console open Performance, Search results, set the date range to the last "
            "3 months, choose Export then Download CSV, and save the zip as "
            f"{folder}/search_performance.zip (its Queries and Pages tables do not join queries "
            "to pages; a csv with query, page, clicks, impressions and position columns does)")


def _market_gap(contract, run_date: str) -> dict | None:
    """The newest keyword gap list of the data service, on or before the run date."""
    base = runstore.runs_dir(contract)
    for day in sorted((p.name for p in base.iterdir()) if base.is_dir() else [], reverse=True):
        if day <= run_date and (base / day / "lists" / "keyword-gap.json").is_file():
            return runstore.load_json(contract, day, "lists/keyword-gap.json")
    return None


def _yes(value) -> str:
    return "not read" if value is None else "yes" if value else "no"


def run_query_map(args: argparse.Namespace) -> int:
    contract, today, run_date = _setup(args)
    access = sources.declared_access(contract, "search_performance")
    end = _date(args.end) if args.end else today - timedelta(days=LAG_DAYS)
    start = _date(args.start) if args.start else end - timedelta(days=query_map.DEFAULT_DAYS - 1)
    if start > end:
        raise BadInput("--from is after --to")
    caveats, window = [], None
    if access == "api" and not args.file:
        site = gsc.property_of(contract, "search_performance")
        service = gsc.build_service(contract.source("search_performance") or {})
        raw = query_map.from_api(service, site, start, end)
        window = collectors.window(start, end)
        caveats.append("API rows are top rows only; dates are Pacific Time")
    else:
        folder = runstore.run_dir(contract, run_date)
        paths = [Path(f) for f in args.file] or exports.find(contract, folder, "search_performance")
        stored = None if paths else _stored_queries(contract, run_date)
        if not paths and stored is None:
            raise Unavailable(f"no stored query list and no export file (access {access}): "
                              f"{_export_help(contract, run_date)}")
        if stored:
            raw = query_map.from_reading(stored.env)
            access, window = stored.env.get("access") or access, stored.env.get("window")
            caveats.append(f"from the stored reading {stored.ref}")
        else:
            raw = query_map.from_tables(exports.read_tables(paths))
            access = "csv"
            caveats.append("export file: it carries its own date range; values shown as not "
                           "available can appear as 0")
        if paths and (args.start or args.end):
            caveats.append("--from and --to do not apply to an export file")
    runstore.save_json(contract, run_date, RAW_FILE,
                       collectors.scrub({"access": access, "window": window, **raw}))
    env = query_map.build(contract, raw, min_impressions=args.min_impressions,
                          exclude=args.exclude, access=access, window=window, caveats=caveats)
    lines = [f"{env['counts']['kept']} of {env['counts']['input']} rows kept"]
    found = _market_gap(contract, run_date)
    if found:
        lines.append(query_map.add_market(env, found))
    resolved = resolve(args.contract, Path(args.cwd) if args.cwd else None)
    note = market_uses.add_query_columns(resolved, run_date, env["rows"])
    if note:
        lines.append(note)
        lines += [f"  {r['query']}: parent {r['parent_topic'] or 'not read'}, intent "
                  f"{', '.join(r['intent'] or []) or 'not read'}, AI answer "
                  f"{_yes(r['ai_answer'])}, branded {_yes(r['branded'])}"
                  + (", out_of_reach" if r["out_of_reach"] else "") for r in env["rows"][:15]]
    lines += [f"{r['priority']} {r['impressions']} impressions, position {r['position']}: "
              f"{r['query']} -> {r['page'] or 'page not known'}" for r in env["rows"][:15]]
    for label, key in (("queries with competing pages", "competing"),
                       ("pages with impressions and no clicks", "no_click_pages")):
        lines.append(f"{label}: {'not available' if env[key] is None else len(env[key])}")
    return _finish(args, contract, run_date, MAP_FILE, env, lines)


def run_trends(args: argparse.Namespace) -> int:
    contract, today, run_date = _setup(args)
    env = trends.build(contract, today, weeks=args.weeks, capability=args.capability)

    def shown(record: dict) -> str:
        return str(record["value"]) if record["value"] is not None else record["state"]

    lines = []
    for series in env["rows"]:
        lines.append(f"{series['family'] or 'site'}: weekly swing clicks "
                     f"{shown(series['swing']['clicks'])}, impressions "
                     f"{shown(series['swing']['impressions'])}")
        lines += [f"  {w['week_start']} clicks {shown(w['clicks'])} "
                  f"impressions {shown(w['impressions'])}" for w in series["weeks"]]
    return _finish(args, contract, run_date, "lists/trends.json", env, lines)


def run_vitals(args: argparse.Namespace) -> int:
    contract, _, run_date = _setup(args)
    bad = [u for u in args.urls if not u.startswith(("http://", "https://"))]
    if bad:
        raise BadInput(f"not an absolute URL: {bad[0]}")
    env = vitals.build(contract, args.urls, args.strategy)
    lines = []
    for row in env["rows"]:
        parts = []
        for name in vitals.METRICS:
            record, rating = row[name], row["rating"][name]
            parts.append(f"{name} {record['value']}" + (f" ({rating})" if rating else "")
                         if record["value"] is not None
                         else f"{name} {record['state']}: {record.get('reason', '')}")
        lines.append(f"{row['url']} [{row['family'] or 'no family'}]: " + "; ".join(parts))
    return _finish(args, contract, run_date, f"lists/web-vitals.{args.strategy}.json", env, lines)
