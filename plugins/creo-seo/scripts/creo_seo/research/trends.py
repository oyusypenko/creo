"""Weekly clicks and impressions for complete weeks, site and per family.

Rules enforced here:

* A week is Monday to Sunday and counts only when it is over (UTC) and every
  one of its days was read; a partial week would read as a fall.
* Daily rows come from stored readings (a later run wins). A run record row
  fills a site week only when its 7 days end on that week's Sunday.
* Family figures are sums of the reported page rows, so they are estimates.
* The normal weekly swing uses the latest unbroken run of weeks only.
"""

from __future__ import annotations

from datetime import date, timedelta
from urllib.parse import urlsplit

from .. import envelope, run_record, runstore, verdict
from ..collectors import days, excluded_map, not_read, number

METRICS = ("clicks", "impressions")
RECORD = {"search_performance": ("google_data_date", "google_clicks_7d", "google_impressions_7d"),
          "bing_performance": ("bing_data_date", "bing_clicks_7d", "bing_impressions_7d")}


def week_list(today: date, weeks: int) -> list[tuple[date, date]]:
    """The last ``weeks`` Monday to Sunday weeks that ended before ``today``."""
    sunday = today - timedelta(days=today.weekday() + 1)
    ends = [sunday - timedelta(weeks=n) for n in range(weeks - 1, -1, -1)]
    return [(end - timedelta(days=6), end) for end in ends]


def daily_data(contract, capability: str) -> tuple[dict, dict]:
    """(day -> totals, day -> {page: totals}) from every stored reading."""
    totals: dict[date, dict] = {}
    pages: dict[date, dict] = {}
    base = runstore.runs_dir(contract)
    for folder in sorted(base.iterdir()) if base.is_dir() else []:
        try:
            run_date = runstore.check_date(folder.name)
        except runstore.RunStoreError:
            continue
        env = runstore.load_reading(contract, run_date, capability)
        if not env or env.get("status") == "unavailable":
            continue
        found: dict[date, dict] = {}
        for row in env.get("rows") or []:
            try:
                day = date.fromisoformat(row.get("date") or "")
            except ValueError:
                continue
            values = {m: row.get(m) for m in METRICS}
            if row.get("breakdown") == "date":
                totals[day] = values
            elif row.get("breakdown") == "page" and row.get("page"):
                found.setdefault(day, {})[row["page"]] = values
        pages.update(found)
    return totals, pages


def record_weeks(contract, capability: str) -> dict[date, dict]:
    """Site weeks held by the run record: data date on a Sunday."""
    path = contract.role_path("run_record")
    if path is None or not path.is_file():
        return {}
    date_column, *columns = RECORD[capability]
    out = {}
    for row in run_record.read(path):
        try:
            end = date.fromisoformat(row.get(date_column) or "")
        except ValueError:
            continue
        if end.weekday() != 6:
            continue
        values = {}
        for metric, column in zip(METRICS, columns):
            try:
                values[metric] = number(float(row.get(column) or ""))
            except (ValueError, OverflowError):
                values[metric] = None
        out[end] = values
    return out


def _sum(values: list, state: str, reason: str | None) -> dict:
    if any(v is None for v in values):
        return not_read("a day of the week has no value")
    return envelope.value(number(sum(values)), state, reason=reason)


def _site_week(start: date, end: date, totals: dict, record: dict, excluded: dict) -> dict:
    wanted = days(start, end)
    used = [d for d in wanted if d.isoformat() not in excluded]
    affected = len(used) < len(wanted)
    reason = f"excludes {len(wanted) - len(used)} excluded day(s)" if affected else None
    state = "estimated" if affected else "measured"
    have = [d for d in used if d in totals]
    if used and len(have) == len(used):
        values = {m: _sum([totals[d][m] for d in used], state, reason) for m in METRICS}
        return {**values, "source": "readings", "excluded_days": affected}
    if end in record:
        values = {m: (envelope.value(record[end][m], state, reason=reason)
                      if record[end][m] is not None else not_read("empty in the run record"))
                  for m in METRICS}
        return {**values, "source": "run record", "excluded_days": affected}
    why = f"only {len(have)} of {len(used)} days were read"
    return {**{m: not_read(why) for m in METRICS}, "source": None, "excluded_days": affected}


def _family_week(contract, family: str, start: date, end: date, totals: dict, pages: dict,
                 excluded: dict) -> dict:
    wanted = days(start, end)
    used = [d for d in wanted if d.isoformat() not in excluded]
    affected = len(used) < len(wanted)

    def unread(why: str) -> dict:
        return {**{m: not_read(why) for m in METRICS}, "excluded_days": affected}

    if not used or any(d not in totals or (d not in pages and totals[d]["impressions"] != 0)
                       for d in used):
        return unread("page rows were not read for every day")
    found = []
    for day in used:
        for page, values in pages.get(day, {}).items():
            match = contract.family_for(urlsplit(page).path or "/")
            if match and match.id == family:
                found.append(values)
    if not found:
        return unread("no page row reported for this family")
    reason = "sum of the reported page rows only (top rows)"
    return {**{m: _sum([v[m] for v in found], "estimated", reason) for m in METRICS},
            "excluded_days": affected}


def family_swing(weeks: list[dict], metric: str) -> dict:
    """verdict.swing over the latest unbroken run of weeks without excluded days."""
    run: list[dict] = []
    for week in reversed(weeks):
        usable = week[metric]["value"] is not None and not week["excluded_days"]
        if usable:
            run.append(week[metric])
        elif run:
            break
    result = verdict.swing([r["value"] for r in reversed(run)])
    if result is None:
        return envelope.value(None, "unavailable",
                              reason=f"{len(run)} unbroken complete week(s); 6 are needed")
    state = "estimated" if any(r["state"] == "estimated" for r in run) else "measured"
    return envelope.value(round(result, 4), state, n=len(run))


def build(contract, today: date, *, weeks: int = 12,
          capability: str = "search_performance") -> dict:
    totals, pages = daily_data(contract, capability)
    record = record_weeks(contract, capability)
    excluded = excluded_map(contract)
    listed = week_list(today, weeks)

    def series(make) -> dict:
        rows = [{"week_start": s.isoformat(), "week_end": e.isoformat(), **make(s, e)}
                for s, e in listed]
        return {"weeks": rows, "swing": {m: family_swing(rows, m) for m in METRICS}}

    site = series(lambda s, e: _site_week(s, e, totals, record, excluded))
    out = [{"family": None, **site}]
    out += [{"family": f.id, **series(lambda s, e, name=f.id: _family_week(
        contract, name, s, e, totals, pages, excluded))} for f in contract.families]
    read = sum(1 for w in site["weeks"] if w["clicks"]["value"] is not None)
    caveats = ["complete Monday to Sunday weeks only", "family null is the whole site"]
    if capability == "search_performance":
        caveats.append("source dates are Pacific Time")
    if excluded:
        caveats.append("weeks with excluded days are estimated and left out of the swing")
    env = envelope.make(
        "trends", out, source="stored readings and run record", access="derived",
        status="unavailable" if not read else "ok" if read == weeks else "partial",
        reason=None if read else f"no complete week of {capability} is stored",
        window={"from": listed[0][0].isoformat(), "to": listed[-1][1].isoformat()},
        caveats=caveats)
    env["capability"] = capability
    return env
