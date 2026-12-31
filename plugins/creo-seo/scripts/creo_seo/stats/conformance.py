"""Which conformance level (L0 to L3) a product's statistics panel reaches.

Shapes come from ``schemas/stats/``. The rules a schema cannot express are
here: counts and not rates, the suppression floor, zero / missing /
suppressed kept apart, AI measurements never mixed, channels from the ordered
enumeration, stated windows and time zone, cohort counts, no personal data.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from pathlib import Path

from .. import envelope, minischema
from . import channels

REPORTS = ("funnel", "landing", "revenue", "families", "crawlers", "assistant")
DOCUMENTS = ("meta", "health", "annotations", *REPORTS)
LEVELS = ("L0", "L1", "L2", "L3")
SUPPRESSED = "suppressed"
DEFAULT_MIN_GROUP = 5
DIMENSIONS = frozenset({"period", "channel", "ai_source", "family", "locale", "path", "bot",
                        "purpose", "verification", "status_class", "day", "client", "tool"})
_REQUIRED = {
    "funnel": ("period", "sessions", "engaged_sessions", "visitors"),
    "landing": ("path", "channel", "sessions"),
    "revenue": ("period", "new_mrr", "revenue", "paying_accounts"),
    "families": ("family", "listed", "intended_index", "intended_noindex"),
    "crawlers": ("hits",),
    "assistant": ("calls", "errors", "accounts", "signups_after_connect",
                  "duration_p50_ms", "duration_p95_ms"),
}
_ENUMS = {"purpose": ("training", "search", "user_triggered", "ads", "unknown"),
          "verification": ("ip_verified", "user_agent_only", "failed")}
_RATE = re.compile(r"(^|_)(rate|ratio|share|percent|percentage|pct|ctr|cvr)($|_)", re.I)
# Engine-reported and panel-sampled AI numbers, or any total across kinds.
_AI_MIX = re.compile(r"^ai_(total|combined|sum|all|exposure|score|visibility|clicks|impressions)"
                     r"|(^|_)(citations?|mentions?)($|_)|generative_ai", re.I)
_PERSONAL = re.compile(r"^(e_?mail|account_id|user_id|user|ip|ip_address|user_agent|name|phone)$", re.I)
_EMAIL = re.compile(r"[^@\s/]+@[^@\s/]+\.[a-z]{2,}", re.I)


@dataclass(frozen=True)
class Finding:
    document: str
    code: str
    message: str
    path: str = ""
    level: str = "error"


class _Sink(list):
    def __init__(self, document: str):
        super().__init__()
        self.document = document

    def add(self, code: str, message: str, path: str = "", level: str = "error") -> None:
        self.append(Finding(self.document, code, message, path, level))


def errors(findings: list[Finding]) -> list[Finding]:
    return [f for f in findings if f.level == "error"]


def _schema_findings(sink: _Sink, document: dict, name: str) -> None:
    for problem in minischema.validate(document, minischema.load_schema(f"stats/{name}")):
        sink.add("schema", problem.message, problem.path, problem.level)


def is_count(cell: object) -> bool:
    return isinstance(cell, int) and not isinstance(cell, bool) and cell >= 0


def _step_ids(meta: dict | None) -> list[str]:
    steps = ((meta or {}).get("funnel") or {}).get("steps") or []
    return [s["id"] for s in steps if isinstance(s, dict) and isinstance(s.get("id"), str)]


def _is_rate(column: str) -> bool:
    """A rate-like name; its own numerator and denominator are counts."""
    return bool(_RATE.search(column)) and not column.endswith(("_numerator", "_denominator"))


def _check_columns(sink: _Sink, columns: list[str]) -> None:
    present = set(columns)
    for column in columns:
        if _PERSONAL.search(column):
            sink.add("personal_data", "no e-mail, account id, IP, user agent or name may leave "
                                      "the interface", column)
        elif _AI_MIX.search(column):
            sink.add("ai_mixed", "engine-reported, site-observed and panel-sampled AI numbers are "
                                 "separate measurements and are never summed or mixed", column)
        elif _is_rate(column):
            if {f"{column}_numerator", f"{column}_denominator"} <= present:
                sink.add("rate", "rates are not returned; the counts are enough", column, "warning")
            else:
                sink.add("rate_without_counts", "a rate without its numerator and denominator is "
                                                "rejected; return the counts", column)


def _numeric_columns(columns: list[str]) -> list[str]:
    return [c for c in columns if c not in DIMENSIONS and not _is_rate(c)]


def _check_cells(sink: _Sink, rows: list[dict]) -> None:
    """Value types, channel enumeration and personal data, row by row."""
    allowed, sources = channels.channels(), channels.ai_source_ids()
    for index, row in enumerate(rows):
        for column, cell in row.items():
            where = f"rows[{index}].{column}"
            if isinstance(cell, str) and _EMAIL.search(cell):
                sink.add("personal_data", "holds what looks like an e-mail address", where)
            if column == "channel":
                if cell not in allowed:
                    sink.add("channel", "not a channel of the ordered enumeration: "
                                        + ", ".join(allowed), where)
                elif cell == "test":
                    sink.add("test_traffic", "test traffic is excluded from every report by default", where)
            elif column == "ai_source":
                if cell is not None and cell not in sources:
                    sink.add("channel", "ai_source must be one of " + ", ".join(sources), where)
                elif cell is not None and row.get("channel", "ai_assistant") != "ai_assistant":
                    sink.add("channel", "ai_source is a dimension of ai_assistant only", where)
            elif column in _ENUMS and cell not in _ENUMS[column]:
                sink.add("enum", "expected one of " + ", ".join(_ENUMS[column]), where)
            elif column not in DIMENSIONS and not _is_rate(column):
                duration = column.startswith("duration_") and isinstance(cell, float) and cell >= 0
                if not (cell is None or cell == SUPPRESSED or is_count(cell) or duration):
                    sink.add("cell", 'expected a count of 0 or more, null (not collected) or '
                                     '"suppressed"', where)


def _suppression_columns(name: str, columns: list[str]) -> list[str]:
    """Columns whose small values identify a small group of people."""
    if name in ("funnel", "landing"):
        return _numeric_columns(columns)
    if name == "revenue":
        return ["paying_accounts"]
    if name == "assistant":
        return ["accounts", "signups_after_connect"]
    return []  # families counts URLs, crawlers counts bot hits: not groups of people


def _check_suppression(sink: _Sink, name: str, rows: list[dict], columns: list[str],
                       min_group: int) -> None:
    for index, row in enumerate(rows):
        for column in _suppression_columns(name, columns):
            cell = row.get(column)
            if is_count(cell) and 0 < cell < min_group:
                sink.add("small_cell", f"{cell} is under the minimum group size {min_group}; it must "
                                       'be "suppressed"', f"rows[{index}].{column}")
        if name == "revenue" and (row.get("paying_accounts") == SUPPRESSED):
            for column in ("new_mrr", "revenue"):
                if is_count(row.get(column)) and row[column] > 0:
                    sink.add("small_cell", "money of a suppressed group must be suppressed too",
                             f"rows[{index}].{column}")
    _check_complement(sink, name, rows, columns)


def _check_complement(sink: _Sink, name: str, rows: list[dict], columns: list[str]) -> None:
    """One suppressed cell beside visible ones can be recovered from a total."""
    periods: dict[object, list[dict]] = {}
    for row in rows:
        periods.setdefault(row.get("period"), []).append(row)
    for period, group in periods.items():
        for column in _suppression_columns(name, columns):
            hidden = sum(row.get(column) == SUPPRESSED for row in group)
            if hidden == 1 and len(group) > 1:
                sink.add("complement", f"only one {column} cell of period {period} is suppressed; a "
                                       "total would reveal it, so suppress a second", column, "warning")


def _check_cohort(sink: _Sink, rows: list[dict], steps: list[str]) -> None:
    if "signup" not in steps:
        return
    later = steps[steps.index("signup") + 1:]
    for index, row in enumerate(rows):
        base = row.get("signup")
        for step in later:
            if is_count(base) and is_count(row.get(step)) and row[step] > base:
                sink.add("cohort", f"{step} exceeds signup; steps after signup are cohort counts",
                         f"rows[{index}].{step}")


def _day(text: object) -> date | None:
    try:
        return date.fromisoformat(text) if isinstance(text, str) and len(text) == 10 else None
    except ValueError:
        return None


def _check_window(sink: _Sink, document: dict, rows: list[dict]) -> None:
    query = document.get("query") or {}
    start, end, grain = _day(query.get("from")), _day(query.get("to")), query.get("grain")
    if not start or not end:
        return
    if start > end:
        sink.add("window", "query.from is after query.to", "query")
        return
    first = {"week": start - timedelta(days=start.weekday()),
             "month": start.replace(day=1)}.get(grain, start)
    for index, row in enumerate(rows):
        if "period" not in row:
            continue
        period, where = _day(row["period"]), f"rows[{index}].period"
        if period is None or not first <= period <= end:
            sink.add("window", "period is not a date inside the query window", where)
        elif grain == "week" and period.weekday() != 0:
            sink.add("window", "weeks start on Monday", where)
        elif grain == "month" and period.day != 1:
            sink.add("window", "a month period is its first day", where)


def _required_columns(name: str, document: dict, meta: dict | None) -> list[str]:
    wanted = list(_REQUIRED[name])
    if name == "funnel":
        wanted += [s for s in _step_ids(meta) if s != "visit"]
    by = (document.get("query") or {}).get("by") or []
    return wanted + [d for d in by if isinstance(d, str) and d not in wanted]


def check_report(document: object, name: str, meta: dict | None = None,
                 min_group: int | None = None) -> list[Finding]:
    """Every problem of one report in the panel's ``columns`` + ``rows`` form."""
    sink = _Sink(name)
    if not isinstance(document, dict):
        sink.add("schema", "expected a JSON object")
        return sink
    _schema_findings(sink, document, name)
    columns, raw = document.get("columns"), document.get("rows")
    if not (isinstance(columns, list) and all(isinstance(c, str) for c in columns)
            and isinstance(raw, list)):
        return sink
    if len(set(columns)) != len(columns):
        sink.add("columns", "a column is named twice", "columns")
    for column in _required_columns(name, document, meta):
        if column not in columns:
            sink.add("counts_missing", "required column is missing; counts are required (use null "
                                       "when not collected)", column)
    _check_columns(sink, columns)
    rows = []
    for index, row in enumerate(raw):
        if not isinstance(row, list) or len(row) != len(columns):
            sink.add("columns", "a row does not have one cell per column", f"rows[{index}]")
        else:
            rows.append(dict(zip(columns, row)))
    _check_cells(sink, rows)
    _check_window(sink, document, rows)
    floor = min_group or (meta or {}).get("min_group") or DEFAULT_MIN_GROUP
    if (document.get("query") or {}).get("by") or name == "landing":
        _check_suppression(sink, name, rows, columns, floor)
    if name == "funnel":
        _check_cohort(sink, rows, _step_ids(meta))
    stated = (document.get("meta") or {}).get("suppressed_cells")
    actual = sum(cell == SUPPRESSED for row in rows for cell in row.values())
    if is_count(stated) and stated != actual:
        sink.add("suppressed_count", f"meta.suppressed_cells is {stated}, the rows hold {actual}",
                 "meta.suppressed_cells")
    return sink


def check_envelope(document: dict, meta: dict | None = None) -> list[Finding]:
    """The ``funnel`` report as a command adapter prints it (level L0)."""
    sink = _Sink("funnel")
    for problem in envelope.validate(document):
        sink.add("schema", problem.message, problem.path, problem.level)
    if document.get("status") == "unavailable":
        sink.add("unavailable", f"the adapter answered unavailable: {document.get('reason')}")
    rows = document.get("rows")
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        return sink
    if not rows:
        sink.add("counts_missing", "no rows: nothing to check", "rows")
        return sink
    columns = list(dict.fromkeys(c for row in rows for c in row))
    for column in ("period", "sessions"):
        if any(column not in row for row in rows):
            sink.add("counts_missing", "required in every row", column)
    if not set(_numeric_columns(columns)) - {"sessions", "engaged_sessions", "visitors"}:
        sink.add("counts_missing", "no funnel step count beside the sessions", "rows")
    _check_columns(sink, columns)
    _check_cells(sink, rows)
    if set(columns) & {"channel", "ai_source", "family", "locale"}:
        _check_suppression(sink, "funnel", rows, columns,
                           (meta or {}).get("min_group") or DEFAULT_MIN_GROUP)
    _check_cohort(sink, rows, _step_ids(meta) or ["visit", "signup", "activation", "trial", "paid"])
    return sink


def check_document(name: str, document: object, meta: dict | None = None) -> list[Finding]:
    """Schema and code rules for ``meta``, ``health``, ``annotations`` or a report."""
    if name in REPORTS:
        if name == "funnel" and isinstance(document, dict) and "port" in document:
            return check_envelope(document, meta)
        return check_report(document, name, meta)
    sink = _Sink(name)
    if not isinstance(document, dict):
        sink.add("schema", "expected a JSON object")
        return sink
    _schema_findings(sink, document, name)
    if not errors(sink):
        {"meta": _check_meta, "health": _check_health, "annotations": _check_annotations}[name](
            sink, document)
    return sink


def _check_meta(sink: _Sink, meta: dict) -> None:
    steps = _step_ids(meta)
    if len(set(steps)) != len(steps):
        sink.add("funnel", "step ids must be unique", "funnel.steps")
    if meta["funnel"]["primary"] not in steps:
        sink.add("funnel", "the primary step must be one of the steps", "funnel.primary")
    if "funnel" not in meta["reports"]:
        sink.add("reports", "the funnel report must be listed", "reports")
    if "assistant" in meta["reports"] and not meta.get("mcp_semconv_version"):
        sink.add("semconv", "pin the MCP naming convention version used by the assistant report",
                 "mcp_semconv_version")


def _check_health(sink: _Sink, health: dict) -> None:
    for key, ratio in health["coverage"].items():
        top, bottom = (ratio.get("numerator"), ratio.get("denominator")) if isinstance(ratio, dict) else (0, 0)
        if is_count(top) and is_count(bottom) and top > bottom:
            sink.add("coverage", "numerator is larger than denominator", f"coverage.{key}")


def _check_annotations(sink: _Sink, document: dict) -> None:
    for index, item in enumerate(document["annotations"]):
        if len(item["label"]) > 120:
            sink.add("label", "a label has at most 120 characters", f"annotations[{index}].label")
        if _EMAIL.search(item["label"]):
            sink.add("personal_data", "holds what looks like an e-mail address",
                     f"annotations[{index}].label")
        if _day(item["at"][:10]) is None:
            sink.add("window", "expected a date or date-time", f"annotations[{index}].at")


def load_samples(directory: Path) -> tuple[dict, list[Finding]]:
    """``<name>.json`` files of a directory; unreadable JSON is a finding."""
    documents, found = {}, []
    for name in DOCUMENTS:
        path = Path(directory) / f"{name}.json"
        if not path.is_file():
            continue
        try:
            documents[name] = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            found.append(Finding(name, "json", f"cannot read {path.name}: {type(exc).__name__}"))
    return documents, found


def _level_gaps(documents: dict, bad: dict[str, list[Finding]], *, transport: dict | None,
                has_assistant: bool) -> dict[str, list[str]]:
    """What each level still needs; an empty list means met."""
    def need(*names: str) -> list[str]:
        gaps = []
        for name in names:
            if name not in documents:
                gaps.append(f"{name}: not provided")
            elif bad.get(name):
                gaps.append(f"{name}: {len(bad[name])} error(s), first: {bad[name][0].message}"
                            f" ({bad[name][0].path or 'document'})")
        return gaps

    def usable(name: str) -> dict:
        doc = documents.get(name)
        return doc if isinstance(doc, dict) and not bad.get(name) else {}

    funnel, meta = documents.get("funnel"), usable("meta")
    l1 = need("meta", "health")
    if isinstance(funnel, dict) and "port" in funnel:
        l1.append("funnel: a command adapter answer; L1 needs the report over HTTP")
    if meta and "channel" not in meta["reports"].get("funnel", []):
        l1.append("meta.reports.funnel: the channel dimension is missing")
    if transport is not None and not transport.get("token_enforced"):
        l1.append("access: /meta answered without a token")
    assistant = has_assistant or "assistant" in (meta.get("reports") or {})
    l2 = need("landing", "families", "crawlers", *(["assistant"] if assistant else []))
    l3 = need("revenue", "annotations")
    revenue = usable("revenue")
    if revenue and "channel" not in revenue["query"]["by"]:
        l3.append("revenue: not broken down by channel")
    if usable("health") and "signups_with_self_reported" not in usable("health")["coverage"]:
        l3.append("health.coverage.signups_with_self_reported: self-reported attribution is missing")
    if meta and not meta.get("currency"):
        l3.append("meta.currency: needed for revenue")
    return {"L0": need("funnel"), "L1": l1, "L2": l2, "L3": l3}


def check(samples_or_endpoint, *, window: dict | None = None, has_assistant: bool = False) -> dict:
    """State the level reached and why the next one is not.

    ``samples_or_endpoint`` is a mapping of document name to parsed JSON, a
    directory of ``<name>.json`` files, or an object with
    ``fetch_documents(window)`` (see :class:`reader.Endpoint`).
    """
    found: list[Finding] = []
    transport = None
    if isinstance(samples_or_endpoint, Mapping):
        documents = dict(samples_or_endpoint)
    elif isinstance(samples_or_endpoint, (str, Path)):
        documents, found = load_samples(Path(samples_or_endpoint))
    else:
        documents, transport, failures = samples_or_endpoint.fetch_documents(window)
        found = [Finding(name, "fetch", message) for name, message in failures]
    meta = documents.get("meta") if isinstance(documents.get("meta"), dict) else None
    if meta and errors(check_document("meta", meta)):
        meta = None
    for name, document in documents.items():
        found += check_document(name, document, meta)
    bad: dict[str, list[Finding]] = {}
    for finding in errors(found):
        bad.setdefault(finding.document, []).append(finding)
    gaps = _level_gaps(documents, bad, transport=transport, has_assistant=has_assistant)
    reached = None
    for level in LEVELS:
        if gaps[level]:
            break
        reached = level
    upcoming = LEVELS[0] if reached is None else next(iter(LEVELS[LEVELS.index(reached) + 1:]), None)
    stated = meta.get("level") if meta else None
    if stated and (reached is None or LEVELS.index(stated) > LEVELS.index(reached)):
        found.append(Finding("meta", "stated_level",
                             f"meta states {stated}, the documents reach {reached or 'no level'}", "level"))
    not_checked = ["search and change blocks read from the run record (panel pages, not the interface)",
                   "token scope limited to GET, rate limit and access log"]
    if transport is None:
        not_checked.insert(0, "HTTP transport and the token (sample files were checked)")
    return {"level": reached, "stated_level": stated, "next_level": upcoming,
            "why_not_next": gaps.get(upcoming, []) if upcoming else [],
            "levels": {level: {"met": not gaps[level], "missing": gaps[level]} for level in LEVELS},
            "findings": [asdict(f) for f in found], "not_checked": not_checked}
