"""Owner's export files (csv, or a zip of csv files) from the two consoles.

Rules enforced here: a table of exactly 1,000 rows is truncated; totals come
from the daily (chart) series, never from table rows; a zero total from an
export is ``not_read``, because an export turns an unavailable value into 0.
A links export holds a capped table, so its
rows are never counted into a total. Column names are matched loosely: the export layouts were not verified against
files downloaded from the live consoles. Excel files are not read.
"""

from __future__ import annotations

import csv
import io
import re
import zipfile
from datetime import date, datetime
from pathlib import Path

from .. import envelope
from . import (ROW_CAP, BadInput, Unavailable, not_read, parse_day, reading, seven_day_sum,
               window)

MAX_BYTES = 20_000_000
ZERO_REASON = "zero or missing"
CAPABILITIES = ("search_performance", "bing_performance", "bing_ai_performance", "index_totals",
                "outcomes", "links")


def find(contract, run_folder: Path, capability: str) -> list[Path]:
    """Files named ``<capability>*`` in the run folder (or its exports/), else runs_dir."""
    root = contract.role_path("runs_dir")
    for folder in (run_folder / "exports", run_folder, root):
        if folder and folder.is_dir():
            found = sorted(p for p in folder.glob(f"{capability}*")
                           if p.suffix.lower() in (".csv", ".zip") and p.is_file())
            if found:
                return found
    return []


def read_tables(paths: list[Path]) -> list[dict]:
    """Each table as {"name", "header" (lower case), "rows": list of dicts}."""
    tables = []
    for path in paths:
        try:
            if path.suffix.lower() == ".zip":
                with zipfile.ZipFile(path) as archive:
                    for info in archive.infolist():
                        if info.filename.lower().endswith(".csv"):
                            if info.file_size > MAX_BYTES:
                                raise BadInput(f"{path.name}: {info.filename} is too large")
                            tables.append(_table(info.filename, archive.read(info), path))
            elif path.suffix.lower() == ".csv":
                if path.stat().st_size > MAX_BYTES:
                    raise BadInput(f"{path.name} is too large")
                tables.append(_table(path.name, path.read_bytes(), path))
            else:
                raise BadInput(f"{path.name}: only .csv and .zip exports are read")
        except (OSError, zipfile.BadZipFile, csv.Error, UnicodeError) as exc:
            raise BadInput(f"cannot read {path.name}: {type(exc).__name__}") from None
    if not tables:
        raise BadInput("the export holds no csv table")
    return tables


# Reason names of the Page indexing report, matched against sheet and file names.
# Not verified against downloaded files.
INDEX_REASONS = (
    "Server error (5xx)", "Redirect error", "Not found (404)", "Soft 404",
    "Blocked due to unauthorized request (401)", "Blocked due to access forbidden (403)",
    "Blocked due to other 4xx issue", "Blocked by robots.txt", "Excluded by 'noindex' tag",
    "Page with redirect", "Crawled - currently not indexed", "Discovered - currently not indexed",
    "Alternate page with proper canonical tag", "Duplicate without user-selected canonical",
    "Duplicate, Google chose different canonical than user", "Indexed, though blocked by robots.txt",
    "Page indexed without content")
_REASON_LINE = re.compile(r"(?i)^(?:issue|reason)\s*:\s*(.+)$")


def _header_reason(lines: list[list[str]]) -> str | None:
    """Remove an "Issue: X" or "Issue,X" line above the header and return X."""
    if not lines:
        return None
    cells = [c.strip() for c in lines[0]]
    found = _REASON_LINE.match(",".join(cells).rstrip(","))
    if found:
        lines.pop(0)
        return found[1].strip()
    above_urls = len(lines) > 1 and any("url" in c.strip().lower() for c in lines[1])
    if above_urls and len(cells) == 2 and cells[0].lower() in ("issue", "reason"):
        lines.pop(0)
        return cells[1] or None
    return None


def _named_reason(name: str) -> str | None:
    """The longest known reason contained in a sheet or file name."""
    def plain(text: str) -> str:
        return re.sub(r"[^a-z0-9]", "", text.lower())
    found = [r for r in INDEX_REASONS if plain(r) in plain(name)]
    return max(found, key=len, default=None)


def _table(name: str, data: bytes, path: Path) -> dict:
    lines = [line for line in csv.reader(io.StringIO(data.decode("utf-8-sig"))) if line]
    reason = _header_reason(lines)
    header = [h.strip().lower() for h in (lines[0] if lines else [])]
    rows = [dict(zip(header, (c.strip() for c in line))) for line in lines[1:]]
    return {"name": Path(name).stem, "header": header, "rows": rows, "reason": reason,
            "file": path.name}


def _num(text: str | None) -> float | int | None:
    """None for '', '~', '-' and anything that is not a number."""
    cleaned = (text or "").replace(",", "").replace("%", "").strip()
    try:
        value = float(cleaned)
    except ValueError:
        return None
    if value != value or value in (float("inf"), float("-inf")):
        return None
    return int(value) if value.is_integer() else value


def _day(text: str) -> date | None:
    found = parse_day(text)
    if found:
        return found
    try:
        return datetime.strptime(text, "%m/%d/%Y").date()
    except ValueError:
        return None


def _column(header: list[str], *words: str) -> str | None:
    """The first header equal to, else containing, one of the words."""
    for test in (lambda h, w: h == w, lambda h, w: w in h):
        for word in words:
            for name in header:
                if test(name, word):
                    return name
    return None


METRICS = {
    "search_performance": {"clicks": ("clicks",), "impressions": ("impressions",),
                           "ctr": ("ctr",), "position": ("position",)},
    "bing_performance": {"clicks": ("clicks",), "impressions": ("impressions",),
                         "ctr": ("ctr",), "position": ("avg. position", "position")},
    "bing_ai_performance": {"citations": ("citations",), "cited_pages": ("cited pages",)},
}
SEVEN_DAY = {
    "search_performance": {"google_clicks_7d": "clicks", "google_impressions_7d": "impressions"},
    "bing_performance": {"bing_clicks_7d": "clicks", "bing_impressions_7d": "impressions"},
    "bing_ai_performance": {"bing_ai_citations_7d": "citations"},
}


def _generic(capability: str, tables: list[dict]) -> tuple[list[dict], dict[str, dict]]:
    """Rows of every table, and the daily series per metric."""
    rows: list[dict] = []
    daily: dict[str, dict] = {m: {} for m in METRICS[capability]}
    for table in tables:
        header = table["header"]
        when = _column(header, "date", "day")
        page = _column(header, "top pages", "page", "url")
        term = _column(header, "top queries", "grounding query", "query", "keyword")
        columns = {m: _column(header, *words) for m, words in METRICS[capability].items()}
        if "cited_pages" in columns and columns["cited_pages"] == page:
            page = None
        kind = "page" if page else "query" if term else "date" if when else None
        if kind is None or not any(columns.values()):
            continue
        for raw in table["rows"]:
            row = {"breakdown": kind}
            for metric, name in columns.items():
                if name:
                    row[metric] = _num(raw.get(name))
            if page:
                row["page"] = raw.get(page)
            if term and kind == "query":
                row["query"] = raw.get(term)
            day = _day(raw.get(when, "")) if when else None
            if day:
                row["date"] = day.isoformat()
            if kind == "date" and day:
                for metric, name in columns.items():
                    if name:
                        daily[metric][day] = row[metric]
            rows.append(row)
    return rows, daily


def build(capability: str, tables: list[dict], excluded: dict[str, str]) -> dict:
    """A reading from export tables."""
    if capability == "index_totals":
        return _build_index(tables)
    if capability == "outcomes":
        return _build_outcomes(tables)
    if capability == "links":
        return _build_links(tables)
    if capability not in METRICS:
        raise Unavailable(f"no export parser for {capability}")
    rows, daily = _generic(capability, tables)
    caveats, status = _cap(tables)
    summary, through = {}, None
    for column, metric in SEVEN_DAY[capability].items():
        series = daily.get(metric) or {}
        dated = [d for d, v in series.items() if v is not None]
        if not dated:
            summary[column] = not_read("the export has no daily series")
            continue
        end = max(dated)
        through = max(through or end, end)
        record, notes = seven_day_sum(series, end, None, excluded)
        if record["value"] == 0:
            record = not_read(ZERO_REASON)
        summary[column] = record
        caveats += [n for n in notes if n not in caveats]
    data_column = {"search_performance": "google_data_date",
                   "bing_performance": "bing_data_date"}.get(capability)
    if data_column:
        summary[data_column] = (envelope.value(through.isoformat()) if through
                                else not_read("the export has no daily series"))
    if not rows:
        raise BadInput(f"the export has no table with {capability} columns")
    stamps = [parse_day(r["date"]) for r in rows if r.get("date")]
    return reading(capability, rows, source="console export", access="csv", caveats=caveats,
                   summary=summary, status=status, data_through=through and through.isoformat(),
                   window=window(min(stamps), max(stamps)) if stamps else None)


def _cap(tables: list[dict]) -> tuple[list[str], str]:
    caveats = ["export file: values shown as not available can appear as 0"]
    cut = [t["name"] for t in tables if len(t["rows"]) == ROW_CAP]
    if cut:
        caveats.append(f"truncated: exactly {ROW_CAP} rows in {', '.join(cut)}; "
                       "an absent item may have data")
    return caveats, "partial" if cut else "ok"


def _build_links(tables: list[dict]) -> dict:
    """The top linking sites table and, when given, the console's own total."""
    rows, totals = [], set()
    for table in tables:
        header = table["header"]
        site = next((h for h in header if h in ("site", "domain", "top linking sites")), None)
        pages, targets = _column(header, "linking pages"), _column(header, "target pages")
        total = next((h for h in header if h in ("linking domains", "total linking domains")), None)
        for raw in table["rows"]:
            if site and (pages or targets) and raw.get(site):
                rows.append({"domain": raw[site],
                             "linking_pages": _num(raw.get(pages)) if pages else None,
                             "target_pages": _num(raw.get(targets)) if targets else None})
            elif total and _num(raw.get(total)) is not None:
                totals.add(_num(raw[total]))
    if not rows and not totals:
        raise BadInput("the export has no top linking sites table")
    caveats, status = _cap(tables)
    if rows:
        caveats.append("the linking sites table is capped: its row count is not the total")
    if len(totals) > 1:
        record = not_read("the export states more than one total")
    elif not totals:
        record = not_read("the export has no linking domains total")
    else:
        record = envelope.value(totals.pop())
        if record["value"] == 0:
            record = not_read(ZERO_REASON)
    if record["value"] is None:
        status = "partial"
    return reading("links", rows, source="console export", access="csv", caveats=caveats,
                   summary={"linking_domains": record}, status=status)


def _table_reasons(tables: list[dict]) -> dict[str, str]:
    """{file: reason} stated by a metadata table (property, value) of that file."""
    found = {}
    for table in tables:
        if table["header"][:2] == ["property", "value"]:
            for raw in table["rows"]:
                if raw.get("property", "").lower() in ("issue", "reason") and raw.get("value"):
                    found[table["file"]] = raw["value"]
    return found


def _build_index(tables: list[dict]) -> dict:
    rows, series = [], {}
    stated, unknown = _table_reasons(tables), []
    for table in tables:
        header = table["header"]
        indexed = next((h for h in header if h == "indexed"), None)
        when, pages = _column(header, "date"), _column(header, "pages")
        reason = _column(header, "reason")
        url = _column(header, "url")
        if url and not (reason and pages):  # a drill-down's URL list
            why = (table["reason"] or stated.get(table["file"]) or _named_reason(table["name"])
                   or _named_reason(table["file"]))
            crawled = _column(header, "last crawled", "last crawl")
            found = [{"breakdown": "url", "reason": why, "url": raw[url],
                      "last_crawl": (raw.get(crawled) or None) if crawled else None}
                     for raw in table["rows"] if raw.get(url)]
            rows += found
            if found and not why:
                unknown.append(f"{table['file']}: {table['name']}")
            continue
        for raw in table["rows"]:
            if indexed and when and _day(raw.get(when, "")):
                day = _day(raw[when])
                series[day] = _num(raw.get(indexed))
                rows.append({"breakdown": "date", "date": day.isoformat(), "indexed": series[day],
                             "not_indexed": _num(raw.get("not indexed"))})
            elif reason and pages:
                rows.append({"breakdown": "reason", "reason": raw.get(reason),
                             "pages": _num(raw.get(pages))})
    if not rows:
        raise BadInput("the export has no page indexing table")
    caveats, status = _cap(tables)
    if unknown:
        caveats.append(f"reason not determined for the URL list in {', '.join(unknown)}")
    last = max((d for d, v in series.items() if v is not None), default=None)
    if last is None:
        record = not_read("the export has no daily series")
    else:
        record = envelope.value(series[last]) if series[last] else not_read(ZERO_REASON)
    return reading("index_totals", rows, source="console export", access="csv", caveats=caveats,
                   summary={"google_indexed": record}, status=status,
                   data_through=last and last.isoformat())


def _build_outcomes(tables: list[dict]) -> dict:
    """Owner's funnel file: period, channel, sessions and one column per step."""
    rows = []
    for table in tables:
        if "period" not in table["header"]:
            continue
        for raw in table["rows"]:
            day = _day(raw.get("period", ""))
            if not day:
                raise BadInput(f"{table['name']}: period is not a date")
            row: dict = {"period": day.isoformat()}
            for name, text in raw.items():
                if name in ("channel", "ai_source", "family", "locale"):
                    row[name] = text or None
                elif name != "period":
                    number = _num(text)
                    row[name] = "suppressed" if text == "suppressed" else (
                        int(number) if number is not None else None)
            rows.append(row)
    if not rows:
        raise BadInput("the outcomes file needs a period column and rows")
    caveats, status = _cap(tables)
    return reading("outcomes", rows, source="owner file", access="csv", caveats=caveats,
                   status=status)
