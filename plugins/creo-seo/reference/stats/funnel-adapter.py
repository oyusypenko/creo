#!/usr/bin/env python3
"""Reference command adapter (level L0): the funnel report from a small CSV.

Copy it into the project and declare:

    [adapters]
    outcomes = "python3 scripts/seo/funnel-adapter.py --csv docs/seo/funnel.csv"

The engine calls ``<command> funnel --from D --to D --grain G --by DIMS``; the
plain port form ``<command> --from D --to D`` works too. The CSV holds daily
aggregates only (no person-level rows):

    date,channel,ai_source,family,locale,sessions,engaged_sessions,visitors,signup,paid

Every column after ``locale`` is a count; an empty cell means "not collected"
and stays null. Cells under the minimum group size are "suppressed". Standard
library only. Replace ``read_rows`` with fixed aggregate queries when the data
lives in a database; never accept query text as an argument.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import date, datetime, timedelta, timezone

DIMENSIONS = ("channel", "ai_source", "family", "locale")


def read_rows(path: str, start: date, end: date) -> tuple[list[dict], list[str], str | None]:
    """CSV rows inside the window without test traffic, measure names, last date."""
    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        measures = [c for c in reader.fieldnames or [] if c not in ("date", *DIMENSIONS)]
        rows, latest = [], None
        for row in reader:
            day = date.fromisoformat(row["date"])
            latest = max(latest, day) if latest else day
            if start <= day <= end and row.get("channel") != "test":
                rows.append({**row, "date": day})
    return rows, measures, min(latest, end).isoformat() if latest else None


def period_of(day: date, grain: str) -> str:
    if grain == "week":
        day -= timedelta(days=day.weekday())
    elif grain == "month":
        day = day.replace(day=1)
    return day.isoformat()


def aggregate(rows: list[dict], measures: list[str], grain: str, by: list[str]) -> list[dict]:
    groups: dict[tuple, list[dict]] = {}
    for row in rows:
        key = (period_of(row["date"], grain), *((row.get(d) or None) for d in by))
        groups.setdefault(key, []).append(row)
    out = []
    for key, members in sorted(groups.items(), key=lambda item: [str(v) for v in item[0]]):
        line = {"period": key[0], **dict(zip(by, key[1:]))}
        several_days = len({m["date"] for m in members}) > 1
        for name in measures:
            cells = [m.get(name, "") for m in members]
            # Visitors are never summed across days (spec section 3).
            unknown = any(c in ("", None) for c in cells) or (name == "visitors" and several_days)
            line[name] = None if unknown else sum(int(c) for c in cells)
        out.append(line)
    return out


def suppress(rows: list[dict], measures: list[str], floor: int) -> None:
    """Hide small cells, and a second one where a total would reveal a single one."""
    periods: dict[str, list[dict]] = {}
    for row in rows:
        periods.setdefault(row["period"], []).append(row)
    for group in periods.values():
        for name in measures:
            small = [r for r in group if r[name] is not None and 0 < r[name] < floor]
            for row in small:
                row[name] = "suppressed"
            if len(small) == 1:
                shown = [r for r in group if isinstance(r[name], int) and r[name] > 0]
                if shown:
                    min(shown, key=lambda r: r[name])[name] = "suppressed"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="funnel report from a CSV")
    parser.add_argument("report", nargs="?", default="funnel")
    parser.add_argument("--csv", required=True)
    parser.add_argument("--from", dest="start", required=True, type=date.fromisoformat)
    parser.add_argument("--to", dest="end", required=True, type=date.fromisoformat)
    parser.add_argument("--grain", choices=("day", "week", "month"), default="week")
    parser.add_argument("--by", default="channel,family")
    parser.add_argument("--min-group", type=int, default=5)
    args = parser.parse_args(argv)
    by = [d for d in args.by.split(",") if d and d != "none"]
    if args.report != "funnel" or set(by) - set(DIMENSIONS):
        print("this adapter serves only the funnel report by channel, ai_source, family, locale",
              file=sys.stderr)
        return 3
    try:
        rows, measures, through = read_rows(args.csv, args.start, args.end)
        table = aggregate(rows, measures, args.grain, by)
    except (OSError, ValueError, KeyError) as exc:
        print(f"cannot read the funnel CSV: {type(exc).__name__}", file=sys.stderr)
        return 3
    if by:
        suppress(table, measures, args.min_group)
    print(json.dumps({
        "port": "outcomes", "spec": 1, "status": "ok", "reason": None,
        "source": "daily funnel CSV", "access": "command",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "data_through": through,
        "window": {"from": args.start.isoformat(), "to": args.end.isoformat()},
        "caveats": ["visitors are null for periods of more than one day"],
        "rows": table,
    }))
    return 0


if __name__ == "__main__":
    sys.exit(main())
