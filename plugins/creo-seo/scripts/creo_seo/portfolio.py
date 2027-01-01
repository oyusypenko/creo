"""The cross-project board: read every listed product, write one private file.

The board holds several products' numbers, so it is never written inside a
listed project or a git work tree. Projects are only read
(plugins/creo-seo/docs/ISSUE-CATALOG.md section 4).
"""

from __future__ import annotations

import json
import re
import tomllib
from datetime import date, timedelta
from pathlib import Path

from . import catalog, doctor, lessons, market, minischema
from . import path as journey
from .credentials import engine_home
from .resolver import Resolved, discover, resolve

NOT_READ = "not read"
NOT_HELD = "-"  # no source declared: nothing to read
OPEN_STATES = ("open", "in hold", "waiting on owner")
NUMBER_COLUMNS_SKIPPED = frozenset((
    "run_date", "engine_version", "stage", "google_data_date", "bing_data_date", "run_state",
    "alarms", "change", "change_state", "last_change_verdict", "change_id", "not_read", "notes"))
_CATALOG_ID = re.compile(r"\b[A-Z]{3}-\d{2}\b")
MAX_OWNER_ITEMS = 3


class PortfolioError(Exception):
    """A usage error (exit 2) or a refusal (exit 1)."""

    def __init__(self, message: str, exit_code: int = 2):
        super().__init__(message)
        self.exit_code = exit_code


def list_file() -> Path:
    return engine_home() / "portfolio.toml"


def projects() -> list[dict]:
    """The listed projects, in the order they were added."""
    path = list_file()
    if not path.exists():
        return []
    try:
        with path.open("rb") as handle:
            data = tomllib.load(handle)
    except (tomllib.TOMLDecodeError, UnicodeDecodeError, OSError) as exc:
        raise PortfolioError(f"{path}: cannot be read: {exc}") from None
    problems = minischema.errors(minischema.validate(data, minischema.load_schema("portfolio")))
    if problems:
        raise PortfolioError(f"{path}: " + "; ".join(f"{p.path}: {p.message}" for p in problems))
    return data.get("project", [])


def _save(items: list[dict]) -> None:
    text = "# Projects shown on the portfolio board (creo_seo.py portfolio).\n"
    for item in items:
        text += (f"\n[[project]]\nlabel = {json.dumps(item['label'])}\n"
                 f"path = {json.dumps(item['path'])}\n")
    path = list_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)


def add(target: str, label: str, cwd: Path) -> dict:
    """Add a contract file, or a directory in which one is discovered."""
    where = (cwd / Path(target).expanduser()).resolve()
    contract = discover(None, where) if where.is_dir() else discover(str(where), cwd)
    items = projects()
    if not re.fullmatch(r"[^\n|]{1,60}", label):
        raise PortfolioError("a label is 1 to 60 characters without '|' or a line break")
    if any(i["label"] == label for i in items):
        raise PortfolioError(f"the label {label!r} is already used")
    if any(i["path"] == str(contract) for i in items):
        raise PortfolioError(f"{contract} is already listed")
    item = {"label": label, "path": str(contract)}
    _save(items + [item])
    return item


def remove(label: str) -> None:
    items = projects()
    kept = [i for i in items if i["label"] != label]
    if len(kept) == len(items):
        raise PortfolioError(f"no project with the label {label!r}")
    _save(kept)


def _root_of(contract_path: str) -> Path:
    parent = Path(contract_path).parent
    return (parent.parent if parent.name == ".creo" else parent).resolve()


def check_destination(out: Path, items: list[dict]) -> Path:
    """Refuse a board path inside a listed project or any git work tree."""
    target = out.resolve()
    for item in items:
        root = _root_of(item["path"])
        if target.is_relative_to(root):
            raise PortfolioError(f"refused: {target} is inside the project {item['label']} "
                                 f"({root}); the board stays outside every repository", 1)
    for parent in target.parents:
        if (parent / ".git").exists():
            raise PortfolioError(f"refused: {target} is inside the git work tree {parent}; "
                                 "the board stays outside every repository", 1)
    return target


def _rows(resolved: Resolved) -> list[dict]:
    path = resolved.contract.role_path("run_record")
    if path is None or not path.is_file():
        return []
    from . import run_record

    return run_record.read(path)


def _not_read(row: dict) -> dict[str, str]:
    """The run record's "column:reason" list."""
    out = {}
    for part in re.split(r"[;|]", row.get("not_read") or ""):
        column, _, reason = part.strip().partition(":")
        if column:
            out[column] = reason.strip()
    return out


def _number(text: str | None) -> float | None:
    try:
        return float(text) if text else None
    except ValueError:
        return None


def _cell(row: dict | None, column: str) -> str:
    if row is None:
        return NOT_HELD
    if row.get(column):
        return row[column]
    missed = _not_read(row)
    if column in missed:
        return f"{NOT_READ} ({missed[column]})" if missed[column] else NOT_READ
    return NOT_HELD


def _earlier(rows: list[dict], latest: dict) -> dict | None:
    """The newest row at least four weeks older than the latest."""
    limit = date.fromisoformat(latest["run_date"]) - timedelta(days=28)
    older = [r for r in rows if date.fromisoformat(r["run_date"]) <= limit]
    return older[-1] if older else None


def _numbers(rows: list[dict]) -> list[dict]:
    if not rows:
        return []
    from . import run_record

    latest = rows[-1]
    before = _earlier(rows, latest)
    out = []
    for column in run_record.STANDARD_COLUMNS:
        if column in NUMBER_COLUMNS_SKIPPED:
            continue
        now, then = _number(latest.get(column)), _number((before or {}).get(column))
        change = NOT_HELD if now is None or then is None else f"{now - then:+g}"
        out.append({"column": column, "last": _cell(latest, column),
                    "earlier": _cell(before, column), "change": change})
    return out


def _alarms(row: dict | None) -> list[str]:
    text = (row or {}).get("alarms") or ""
    return [a for a in (p.strip() for p in re.split(r"[;,|]", text)) if a and a != "none"]


def _last_report(resolved: Resolved, rows: list[dict]) -> str | None:
    folder = resolved.contract.role_path("runs_dir")
    if folder is None or not rows:
        return None
    path = folder / rows[-1]["run_date"] / "report.md"
    return path.read_text(encoding="utf-8") if path.is_file() else None


def owner_items(report: str | None) -> list[str]:
    """The first bullets under a heading of the report that names the owner."""
    out, inside = [], False
    for line in (report or "").splitlines():
        if line.startswith("#"):
            inside = "owner" in line.lower()
        elif inside:
            match = re.match(r"\s{0,3}(?:[-*]|\d+\.)\s+(.*\S)", line)
            if match:
                out.append(match[1])
    return out[:MAX_OWNER_ITEMS]


def _ruled_out_locally(resolved: Resolved) -> set[str]:
    """Catalog ids under "Measured or ruled out here" that say ruled out."""
    path = resolved.contract.role_path("local_rules")
    if path is None or not path.is_file():
        return set()
    out, inside = set(), False
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            inside = "ruled out" in line.lower()
        elif inside and "ruled out" in line.lower():
            out.update(_CATALOG_ID.findall(line))
    return out


def _findings(resolved: Resolved, rows: list[dict]):
    """(catalog id, status) of every finding saved by the latest run's checks.

    A finding has ``level`` and ``state``: fail or warn is open, unless it was
    not read. Some checks add ``status``, which then decides.
    """
    folder = resolved.contract.role_path("runs_dir")
    if folder is None or not rows:
        return
    for path in sorted((folder / rows[-1]["run_date"] / "checks").glob("*.json")):
        try:
            stack = [json.loads(path.read_text(encoding="utf-8"))]
        except (OSError, ValueError):
            continue
        while stack:
            item = stack.pop()
            if isinstance(item, list):
                stack += item
            elif isinstance(item, dict):
                stack += item.values()
                if isinstance(item.get("catalog_id"), str):
                    status = str(item.get("status") or "")
                    if not status and item.get("level") in ("fail", "warn") \
                            and item.get("state") not in ("not_read", "unavailable"):
                        status = "open"
                    yield item["catalog_id"], status.replace("_", " ")


def issues(resolved: Resolved, rows: list[dict], changes: list[dict], lesson_rows: list[dict],
           today: date, known: set[str]) -> dict[str, str]:
    """Catalog id -> state on this product.

    Evidence, weakest first: a lesson in the outbox, a finding of the last
    run's checks, the latest change that addresses the entry. A disabled check
    or a local "ruled out" line wins over all of them.
    """
    out: dict[str, str] = {r["catalog_id"]: "open" for r in lesson_rows
                           if isinstance(r.get("catalog_id"), str)}
    for key, status in _findings(resolved, rows):
        if status == "waiting on owner":
            out[key] = status
        elif status in ("open", "fail", "finding"):
            out.setdefault(key, "open")
    for change in changes:
        key = change.get("catalog_id") or change.get("addresses")
        if key not in known or change.get("state") == "withdrawn":
            continue
        verdict, hold = change.get("verdict"), change.get("hold_until") or ""
        if verdict == "worked":
            out[key] = "fixed"
        elif verdict is None and hold > today.isoformat():
            out[key] = f"in hold (until {hold})"
        else:
            out[key] = "open"
    for key in set(resolved.contract.disabled_checks) | _ruled_out_locally(resolved):
        out[key] = "ruled out here"
    return {key: state for key, state in sorted(out.items()) if key in known}


def _changes(resolved: Resolved) -> tuple[list[dict], dict]:
    if resolved.contract.role_path("ledgers_dir") is None:
        return [], {"judged": 0, "by_evidence": {}}
    from . import verdict

    return verdict.changes(resolved), verdict.summary(resolved)


def _approval_count(resolved: Resolved) -> int:
    from . import approvals

    return sum(not record["problems"] for record in approvals.load(resolved.contract))


def _plan(resolved: Resolved) -> str:
    """Phase and "verified/accepted" of the action plan."""
    from . import actionplan, ledgers

    try:
        state = actionplan.progress(resolved.contract)
    except ledgers.LedgerError:
        return NOT_READ
    return f"{state['phase']} {state['verified']}/{state['accepted']}"


def read_product(item: dict, today: date, entries: list) -> dict:
    """Everything the board shows about one product; reading only."""
    resolved = resolve(item["path"])
    contract = resolved.contract
    rows = _rows(resolved)
    latest = rows[-1] if rows else None
    changes, summary = _changes(resolved)
    try:
        lesson_rows = lessons.listing(contract)
    except lessons.LessonError:
        lesson_rows = []
    known = {e.id for e in entries}
    awaiting = [{"id": c["id"], "family": c.get("family"), "statement": c.get("statement"),
                 "grade_on": c.get("grade_on"),
                 "due": str(c.get("grade_on", "")) <= today.isoformat()}
                for c in changes
                if c.get("verdict") is None and c.get("state") != "withdrawn"]
    return {
        "label": item["label"], "site": contract.name, "stage": contract.stage,
        "schema": contract.schema, "plan": _plan(resolved),
        "path": journey.short(journey.compute(resolved, today.isoformat())),
        "engine_version": (latest or {}).get("engine_version") or NOT_HELD,
        "conformance": doctor.conformance(resolved)["level"],
        "panel": "configured" if contract.stats else "none",
        "approvals": _approval_count(resolved),
        "last_run": latest["run_date"] if latest else None,
        "run_state": (latest or {}).get("run_state") or NOT_HELD,
        "days_since": (today - date.fromisoformat(latest["run_date"])).days if latest else None,
        "paused": bool(contract.schedule.get("paused")),
        "alarms": _alarms(latest),
        "numbers": _numbers(rows),
        "issues": issues(resolved, rows, changes, lesson_rows, today, known),
        "applicable": len(catalog.applicable(resolved, entries)),
        "disabled": len(contract.disabled_checks),
        "last_change": changes[-1] if changes else None,
        "awaiting": awaiting,
        "hits": summary,
        "owner_items": owner_items(_last_report(resolved, rows)),
        "linking_domains": market.board_cell(contract, today.isoformat()),
        **market.board_cells(contract, today.isoformat()),
        "outbox": sum(not r.get("promoted_as") for r in lesson_rows),
    }


def build(today: date, items: list[dict] | None = None) -> dict:
    """The board as data. A product that cannot be read carries its diagnosis."""
    entries = catalog.load()[0]
    products, unreadable = [], []
    for item in projects() if items is None else items:
        try:
            products.append(read_product(item, today, entries))
        except Exception as exc:  # one broken product must not stop the board
            text = getattr(exc, "diagnosis", None) or str(exc) or type(exc).__name__
            unreadable.append({"label": item["label"], "path": item["path"], "diagnosis": text})
    shared: dict[str, list[str]] = {}
    for product in products:
        for key, state in product["issues"].items():
            if state.startswith(OPEN_STATES):
                shared.setdefault(key, []).append(product["label"])
    titles = {e.id: e.title for e in entries}
    return {"date": today.isoformat(), "products": products, "unreadable": unreadable,
            "shared": [{"id": k, "title": titles[k], "products": v}
                       for k, v in sorted(shared.items()) if len(v) > 1],
            "titles": titles}


def _table(header: list[str], rows: list[list]) -> list[str]:
    def clean(value) -> str:
        return " ".join(str(value).split()).replace("|", "\\|")

    return ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)] + [
        "| " + " | ".join(clean(v) for v in row) + " |" for row in rows]


def _standing(products: list[dict]) -> list[str]:
    return _table(
        ["Product", "Stage", "Engine", "Schema", "Conformance", "Statistics panel", "Last run",
         "Run state", "Days since", "Approvals", "Catalog applicable", "Disabled",
         "Phase (verified/accepted)", "Linking domains (estimate)", "Authority (estimate)",
         "AI answers (estimate)", "Path"],
        [[p["label"], p["stage"], p["engine_version"], p["schema"], p["conformance"], p["panel"],
          p["last_run"] or "never", p["run_state"] + (" (schedule paused)" if p["paused"] else ""),
          NOT_HELD if p["days_since"] is None else p["days_since"], p["approvals"],
          p["applicable"], p["disabled"], p["plan"],
          p["linking_domains"], p["authority"], p["ai_answers"], p["path"]] for p in products])


def _change_lines(p: dict) -> list[str]:
    last = p["last_change"]
    if not last:
        lines = ["No change in the ledger."]
    else:
        lines = [" ".join(
            f"{last['id']}: {last.get('statement')} Live since {last.get('live') or 'not live'}; "
            f"grading date {last.get('grade_on')}; verdict {last.get('verdict') or 'none yet'} "
            f"({last.get('evidence') or 'no evidence level'}).".split())]
    lines.append("")
    if p["awaiting"]:
        lines += ["Awaiting a verdict:", ""] + [
            f"- {c['id']} ({c['family']}), grade on {c['grade_on']}{', DUE' if c['due'] else ''}"
            for c in p["awaiting"]]
    else:
        lines.append("No change awaits a verdict.")
    hits = p["hits"]
    lines += ["", f"Judged changes: {hits['judged']}"]
    lines += [f"- {level}: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items()))
              for level, counts in sorted(hits["by_evidence"].items())]
    return lines


def render(board: dict) -> str:
    """The board in the section order of ISSUE-CATALOG.md."""
    products = board["products"]
    out = ["# Portfolio board", "", f"Written {board['date']}. Private: names products and their "
           "numbers. Keep it outside every repository.", "", "## Standing", ""]
    out += _standing(products) if products else ["No product could be read."]
    out += ["", "## Alarms", ""]
    out += [f"- {p['label']}: {', '.join(p['alarms']) or 'none open'}" for p in products]
    out += ["", "## Numbers"]
    for p in products:
        out += ["", f"### {p['label']}", ""]
        out += _table(["Column", "Last run", "Four weeks earlier", "Change"],
                      [[n["column"], n["last"], n["earlier"], n["change"]] for n in p["numbers"]]
                      ) if p["numbers"] else ["No run recorded."]
    out += ["", "## Issues"]
    for p in products:
        out += ["", f"### {p['label']}", ""]
        out += _table(["Entry", "Title", "State"],
                      [[k, board["titles"][k], v] for k, v in p["issues"].items()]
                      ) if p["issues"] else ["No catalog entry is recorded for this product."]
    out += ["", "## Last change"]
    for p in products:
        out += ["", f"### {p['label']}", ""] + _change_lines(p)
    out += ["", "## Owner items"]
    for p in products:
        out += ["", f"### {p['label']}", ""]
        out += [f"- {i}" for i in p["owner_items"]] or ["None in the last report."]
    out += ["", "## Outbox", ""]
    out += [f"- {p['label']}: {p['outbox']} lessons waiting for review" for p in products]
    out += ["", "## Open on two or more products", ""]
    out += _table(["Entry", "Title", "Products"],
                  [[s["id"], s["title"], ", ".join(s["products"])] for s in board["shared"]]
                  ) if board["shared"] else ["None."]
    if board["unreadable"]:
        out += ["", "## Not readable"]
        for item in board["unreadable"]:
            out += ["", f"### {item['label']}", "", f"Contract: {item['path']}", "", "```",
                    item["diagnosis"], "```"]
    return "\n".join(out) + "\n"


def write_board(today: date, out: Path | None = None) -> tuple[Path, dict]:
    """Check the destination first, then read the products and write the file."""
    items = projects()
    if not items:
        raise PortfolioError("no project is listed; add one with: portfolio add PATH --label L")
    target = check_destination(out or engine_home() / "board.md", items)
    board = build(today, items)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(render(board), encoding="utf-8")
    return target, board
