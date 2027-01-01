"""The baseline: one full first audit, read into one findings register.

A baseline is a run of kind baseline in the normal run folder, with its own
state file ``baseline.json`` (``plan.json`` belongs to the weekly run). Rules
held here:

* a step whose source is not declared starts as ``not_read`` with the reason;
* a step is ``done`` only when one of its output files exists (``contract`` and
  ``codebase`` excepted), and a failed reading does not count;
* a reading that was not read becomes the step's status, never a finding;
* one problem (catalog id, else normalized message; family; kind) is one row,
  with every place it was seen under ``sources``;
* a finding keeps its id from one baseline to the next, and is listed as
  ``resolved`` only when everything that produced it was read again;
* nothing is finished while a step is ``pending``.
"""

from __future__ import annotations

import hashlib
import json
import re
import tomllib
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from . import market, catalog, credentials, minischema, ports, readonly, rolestate, runstore, setup_gaps

STATE_FILE = "baseline.json"
REGISTER_FILE = "lists/findings.json"
ADDED_FILE = "lists/findings-added.json"
HARNESS_FILE = "lists/harness.json"
CONTRACT_FILE = "lists/contract.json"   # rewritten by every collect
KINDS_FILE = Path(__file__).resolve().parents[2] / "reference" / "fix-kinds.toml"
KINDS = ("code", "edge", "console", "schedule", "content", "offsite", "tracking", "harness",
         "decision")
LEVELS = ("fail", "warn", "info")
READ_STATES = ("measured", "sampled", "estimated")
# Written by the weekly and daily routines: watches and gates, not site findings.
ROUTINE_CHECKS = ("gate.json", "alarms.json", "daily.json")


@dataclass(frozen=True)
class Step:
    name: str
    needs: tuple[str, ...]      # any one of these capabilities, roles or sections
    outputs: tuple[str, ...]    # globs inside the run folder
    commands: tuple[str, ...]   # {d}: the run date


def _readings(*names: str) -> tuple[str, ...]:
    return tuple(f"readings/{n}{tail}" for n in names for tail in (".json", ".*.json"))


_GOOGLE = ("search_performance", "search_ai_performance", "index_totals", "url_inspection",
           "sitemaps_status", "links")
_BING = ("bing_performance", "bing_ai_performance")
_MARKET = ("market_links", "market_keywords", "market_ranks", "market_ai", "market_crawl", "market_serp")

STEPS = (
    Step("contract", (), (), ("doctor (recorded by baseline start)",)),
    Step("harness", (), (HARNESS_FILE,), ("migrate harness --save --today {d}",)),
    Step("codebase", (), (), ("baseline add-finding --step codebase ... --today {d}; "
                              "baseline step codebase --status done --today {d}",)),
    Step("site", (), ("checks/site-verify.json", "checks/site-robots.json",
                      "checks/site-sitemaps.json", "checks/site*.json", "checks/crawl.json", "lists/crawl.json",
                      *_readings("live_check")),
         ("site verify --save --today {d}", "site robots --save --today {d}",
          "site sitemaps --save --today {d}", "site crawl --save --today {d}")),
    Step("families", (), ("checks/audit.json", "checks/audit.*.json", "checks/families*.json",
                          "checks/index-policy.json", "checks/removal.json",
                          *_readings("family_counts")),
         ("families counts --today {d}", "families coverage --today {d}",
          "families policy --today {d}", "audit run --family FAMILY --today {d}",
          "audit run --merge --today {d}")),
    Step("search_google", _GOOGLE, _readings(*_GOOGLE),
         ("data plan", "data pull CAPABILITY --run-date {d}",
          "data ingest CAPABILITY --file RECORD.json --run-date {d}")),
    Step("search_bing", _BING, _readings(*_BING),
         ("data pull bing_performance --run-date {d}",
          "data ingest bing_ai_performance --file RECORD.json --run-date {d}")),
    Step("geo_access", (), ("checks/geo-access.json", "checks/geo-integrity.json",
                            "checks/geo-surface.json", "checks/geo-robots.json",
                            "checks/geo-facts-fit.json", "checks/geo-botlogs.json",
                            *_readings("crawler_logs")),
         ("geo access --run-date {d}", "geo integrity --run-date {d}",
          "geo surface --run-date {d}")),
    Step("geo_panel", ("ai_panel", "prompt_panel"),
         ("panel/*.*.*.json", *_readings("ai_panel")),
         ("panel plan --run-date {d}", "panel ingest --file ANSWER.json --run-date {d}",
          "panel report --run-date {d}")),
    Step("offsite", (), ("checks/geo-listings.json", "lists/listings.json",
                         *_readings("listings")), ("geo listings --run-date {d}",)),
    Step("market", _MARKET, ("checks/market.json", *_readings(*_MARKET)),
         ("market plan --routine baseline --run-date {d}",
          "data ingest market_CAPABILITY --file RECORD.json --run-date {d}",
          "market check --run-date {d}")),
    Step("edge", ("edge_config",), ("checks/edge.json", *_readings("edge_config")),
         ("data ingest edge_config --file RECORD.json --run-date {d}",
          "audit run --checks edge --today {d}")),
    Step("tracking", ("outcomes", "analytics", "stats"),
         ("checks/stats*.json", "panel/*.json", *_readings("outcomes", "analytics")),
         ("stats check", "stats read funnel --save --run-date {d}",
          "data pull outcomes --run-date {d}")),
    Step("analysis", (), tuple(f"lists/{n}.json" for n in (
        "loss", "ai-reads", "exposure", "converting-pages", "opportunity", "queue",
        "query-map", "trends")) + ("lists/web-vitals*.json",),
         ("analyze loss --run-date {d}", "analyze exposure --run-date {d}",
          "analyze ai-reads --run-date {d}", "analyze converting-pages --run-date {d}",
          "analyze opportunity --run-date {d}")),
)
STEP_NAMES = tuple(s.name for s in STEPS)
BY_NAME = {s.name: s for s in STEPS}


class BaselineError(ValueError):
    """The baseline cannot do what was asked (exit code 2)."""


class Refused(BaselineError):
    """A rule of the baseline says no (exit code 1)."""


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _save(contract, run_date: str, relative: str, data, schema: str | None = None) -> None:
    if schema:
        broken = minischema.errors(minischema.validate(data, minischema.load_schema(schema)))
        if broken:
            detail = "; ".join(f"{p.path}: {p.message}" for p in broken[:5])
            raise BaselineError(f"{relative} would not be valid: {detail}")
    runstore.save_json(contract, run_date, relative, data)


def load_state(contract, run_date: str) -> dict:
    found = runstore.load_json(contract, run_date, STATE_FILE)
    if found is None:
        raise BaselineError(f"no baseline on {run_date}: run `baseline start --today {run_date}`")
    for step in STEPS:  # an older engine knew fewer steps
        if step.name not in found["steps"]:
            entry = {"status": "not_read", "auto": True,
                     "reason": "this step did not exist when the audit ran"} \
                if found.get("finished_at") else _first_entry(contract, step)
            found["steps"][step.name] = {**entry, "needs": list(step.needs),
                                         "declared": declared(contract, step)}
    return found


def _first_entry(contract, step) -> dict:
    """How a step starts: open, or not read when no source is declared for it."""
    if step.name == "contract":
        return {"status": "done", "reason": None}
    if declared(contract, step):
        return {"status": "pending", "reason": None}
    why = UNDECIDED if step.name == "market" and market.undecided(contract) \
        else _not_declared(step)
    return {"status": "not_read", "auto": True, "reason": why}


def _dated_runs(contract, before: str | None = None) -> list[str]:
    """Run folders that hold a baseline.json, newest first."""
    base = runstore.runs_dir(contract)
    if not base.is_dir():
        return []
    names = [p.name for p in base.iterdir()
             if re.fullmatch(r"\d{4}-\d{2}-\d{2}", p.name) and (p / STATE_FILE).is_file()]
    return sorted((n for n in names if before is None or n < before), reverse=True)


def previous_finished(contract, before: str) -> str | None:
    for day in _dated_runs(contract, before):
        if (runstore.load_json(contract, day, STATE_FILE) or {}).get("finished_at"):
            return day
    return None


def latest_open(contract, today: str) -> str | None:
    """The newest baseline not finished, for a command run on a later day."""
    for day in _dated_runs(contract):
        if day <= today and not (runstore.load_json(contract, day, STATE_FILE) or {}).get(
                "finished_at"):
            return day
    return None


# -- start, step, finish -------------------------------------------------------

def declared(contract, step: Step) -> bool:
    """Is at least one source the step needs declared? Steps without needs: yes."""
    if not step.needs:
        return True
    for need in step.needs:
        if need == "prompt_panel" and contract.role_path("prompt_panel") is not None:
            return True
        if need == "stats" and contract.stats:
            return True
        source = contract.source(need)
        if source is not None and source.get("access", "none") != "none":
            return True
    return False


def _keys(need: str) -> str:
    """The contract key that would make one need of a step readable."""
    if need == "prompt_panel":
        return "paths.prompt_panel with sources.ai_panel"
    return "[stats]" if need == "stats" else f"sources.{need}"


def _not_declared(step: Step) -> str:
    return (f"not declared in the contract: {', '.join(step.needs)}; to have it read, declare "
            f"{' or '.join(_keys(n) for n in step.needs)}")


def unread_at_start(contract) -> list[tuple[str, str]]:
    """(step, why) for every step a baseline would start as not_read."""
    return [(step.name, _not_declared(step)) for step in STEPS if not declared(contract, step)]


UNDECIDED = ('market data is undecided: declare [sources.market_*], or write [market] '
             'service = "none"')


def _doctor(resolved) -> list[dict]:
    from . import doctor
    return [{"id": c.id, "status": c.status, "message": c.message} for c in doctor.run(resolved)]


def start(resolved, today: str, *, unattended: bool = False) -> dict:
    """Create or re-open the baseline of ``today``; recorded answers are kept."""
    contract = resolved.contract
    state = runstore.load_json(contract, today, STATE_FILE) or {
        "run_date": today, "engine_version": resolved.engine_version, "unattended": False,
        "previous_baseline": previous_finished(contract, today), "finished_at": None, "steps": {}}
    state.setdefault("kind", "recheck" if state["previous_baseline"] else "first")
    fresh_panel = _fresh_panel(resolved, today) if state["kind"] == "recheck" else None
    state.update(runstore.unattended_mark(contract, today, STATE_FILE, unattended))
    readonly.mark(resolved, today, state)
    if state.get("finished_at"):
        _save(contract, today, STATE_FILE, state, "baseline")  # only the mark can differ
        return state
    state["doctor"] = _doctor(resolved)
    for step in STEPS:
        entry = state["steps"].get(step.name)
        known = declared(contract, step)
        if entry is not None and not entry.get("auto"):
            entry["declared"] = known
            continue
        entry = _first_entry(contract, step)
        if step.name == "geo_panel" and known and fresh_panel:
            entry = {"status": "skipped", "auto": True, "reason": fresh_panel}
        state["steps"][step.name] = {**entry, "needs": list(step.needs), "declared": known}
    _save(contract, today, STATE_FILE, state, "baseline")
    return state


def _fresh_panel(resolved, today: str) -> str | None:
    """A stored prompt panel is reused while it is fresh: it costs money to ask again."""
    from . import ops  # ops imports modules that import this one

    last = ops.last_panel(resolved.contract, today)
    days = resolved.effective["cadence"]["panel_days"]
    if not last or last == today or ops._age(today, last) >= days:
        return None
    return f"the prompt panel of {last} is still fresh (cadence.panel_days = {days}) and is reused"


def commands(name: str, run_date: str, kind: str = "first") -> str:
    text = "; ".join(c.format(d=run_date) for c in BY_NAME[name].commands)
    if kind == "recheck":  # metered market readings are read again only when old
        text = text.replace("--routine baseline", "--routine audit")
    return text


def outputs(contract, run_date: str, step: Step) -> tuple[list[str], list[str]]:
    """(usable output files, why the others are not usable)."""
    folder = runstore.run_dir(contract, run_date)
    usable, failed = [], []
    for pattern in step.outputs:
        for path in sorted(folder.glob(pattern)):
            name = path.relative_to(folder).as_posix()
            if pattern == "panel/*.json" and path.name.count(".") > 1:
                continue  # a raw answer of the prompt panel, not a statistics report
            if name in usable or not path.is_file():
                continue
            if name.startswith("readings/"):
                reading = runstore.load_json(contract, run_date, name)
                if reading.get("status") == "unavailable":
                    failed.append(f"{path.stem}: {reading.get('reason') or 'unavailable'}")
                    continue
            if name in ("checks/edge.json", "checks/market.json") or name.startswith("checks/site-"):
                # These write their file even when there was nothing to judge.
                rows = (runstore.load_json(contract, run_date, name) or {}).get("findings", [])
                if rows and all(r.get("state") not in READ_STATES for r in rows):
                    failed.append(f"{path.stem}: {rows[0].get('message')}")
                    continue
            usable.append(name)
    return usable, failed


def set_step(contract, run_date: str, name: str, status: str, reason: str | None) -> dict:
    state = load_state(contract, run_date)
    _open(state)
    if name not in BY_NAME:
        raise BaselineError(f"unknown step {name!r}; steps: {', '.join(STEP_NAMES)}")
    if status in ("not_read", "skipped"):
        if not (reason or "").strip():
            raise BaselineError(f"--status {status} needs --reason")
    elif name not in ("contract", "codebase"):
        usable, failed = outputs(contract, run_date, BY_NAME[name])
        if not usable:
            why = f" ({'; '.join(failed)})" if failed else ""
            raise Refused(f"{name} is not done: none of its output files is in the run of "
                          f"{run_date}{why}. Run: {commands(name, run_date)}")
    entry = state["steps"][name]
    entry.pop("auto", None)
    entry.update(status=status, reason=credentials.redact(reason) if reason else None)
    _save(contract, run_date, STATE_FILE, state, "baseline")
    return entry


def _open(state: dict) -> None:
    if state.get("finished_at"):
        raise Refused(f"the baseline of {state['run_date']} is finished; start a new one on "
                      "another date")


def finish(resolved, run_date: str) -> dict:
    """Stamp ``finished_at`` once no step is pending; the register is rebuilt first."""
    contract = resolved.contract
    state = load_state(contract, run_date)
    if state.get("finished_at"):
        return state
    register = collect(resolved, run_date)
    state = load_state(contract, run_date)
    pending = [n for n in STEP_NAMES if state["steps"][n]["status"] == "pending"]
    if pending:
        raise Refused(f"not finished: pending steps: {', '.join(pending)}")
    if register.get("came_back"):
        from . import actionplan

        for item_id in register["came_back"]:
            actionplan.reopen(resolved, item_id, today=run_date,
                              reason=f"came back: the re-audit of {run_date} found it again")
    state["finished_at"] = _now()
    _save(contract, run_date, STATE_FILE, state, "baseline")
    return state


# -- identity and kind of a finding --------------------------------------------

_URL = re.compile(r"https?://[^\s\"'<>`]+")
_PATH = re.compile(r"(?:[\w.@\[\]()~-]*/)+[\w.@\[\]()~-]*"
                   r"|[\w@\[\]()-][\w.@\[\]()-]*\.[A-Za-z][A-Za-z0-9]{0,7}(?![\w.])")
_LINE = re.compile(r"(:\d+(?:-\d+)?|#L\d+(?:-L?\d+)?)$")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}(T[\d:.]+Z?)?")
_LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1")


def locations(evidence: str) -> list[str]:
    """The URLs and file paths evidence names, without line numbers and run dates."""
    found = set()
    for url in _URL.findall(evidence):
        parts = urlsplit(url.rstrip(".,;:)"))
        host = (parts.hostname or "").lower()
        path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        found.add(_DATE.sub("<date>", path if host in _LOCAL_HOSTS else host + path))
    for token in _URL.sub(" ", evidence).split():
        token = _LINE.sub("", token.strip("\"'`,;()"))
        match = _PATH.search(token)
        if match and (match.group(0).strip("./")):
            found.add(_DATE.sub("<date>", _LINE.sub("", match.group(0).rstrip("."))))
    return sorted(found)


def evidence_key(evidence: str) -> str:
    return " ".join(locations(evidence)) or " ".join(
        re.sub(r"\d+", "#", _DATE.sub("#", evidence.lower())).split())


def _skeleton(message: str) -> str:
    """A message without the values that move between two runs."""
    text = _DATE.sub("#", _URL.sub("url", message))
    text = re.sub(r"'[^']*'|\"[^\"]*\"", "q", text)
    return " ".join(re.sub(r"\d+(\.\d+)?", "#", text.lower()).split())


def finding_id(prefix: str, family: str | None, *keys: str) -> str:
    digest = hashlib.sha1("|".join(keys).encode("utf-8")).hexdigest()[:10]
    return f"{prefix}:{family or 'site'}:{digest}"


def kinds_table() -> dict:
    return tomllib.loads(KINDS_FILE.read_text(encoding="utf-8"))


def kind_of(table: dict, catalog_id: str | None, check: str, step: str) -> str:
    """By catalog id, catalog family prefix, check name, then step."""
    if catalog_id:
        found = table["catalog"].get(catalog_id) or table["prefix"].get(catalog_id[:3])
        if found:
            return found
    return (table["check"].get(check) or table["check"].get(check.split(".")[0])
            or table["step"].get(step) or table["default"])


def add_finding(contract, run_date: str, *, step: str, kind: str, level: str, message: str,
                evidence: str, family: str | None = None, catalog_id: str | None = None,
                identifier: str | None = None) -> dict:
    """Keep what a person or a model found by reading. Evidence names where."""
    _open(load_state(contract, run_date))
    if step not in BY_NAME:
        raise BaselineError(f"unknown step {step!r}; steps: {', '.join(STEP_NAMES)}")
    if kind not in KINDS or level not in LEVELS:
        raise BaselineError(f"--kind is one of {', '.join(KINDS)}; --level {', '.join(LEVELS)}")
    message = " ".join(credentials.redact(message).split())
    evidence = credentials.redact(evidence).strip()
    if not message:
        raise BaselineError("--message is empty")
    if not locations(evidence):
        raise BaselineError("--evidence must name where it was seen: a file and line, a URL or "
                            "a reading file")
    if family and family not in {f.id for f in contract.families}:
        raise BaselineError(f"unknown family {family!r}")
    if catalog_id and catalog_id not in {e.id for e in catalog.load()[0]}:
        raise BaselineError(f"no catalog entry {catalog_id!r}")
    if identifier and not re.fullmatch(r"[A-Za-z0-9][\w.:-]*", identifier):
        raise BaselineError("--id takes letters, digits and . : _ -")
    identifier = identifier or finding_id(catalog_id or step, family, evidence_key(evidence))
    row = {"id": identifier, "step": step, "kind": kind, "catalog_id": catalog_id,
           "level": level, "family": family, "state": "measured", "evidence": evidence,
           "message": message}
    document = runstore.load_json(contract, run_date, ADDED_FILE) or {"findings": []}
    for old in document["findings"]:
        if old["id"] == identifier and old["message"] != message:
            raise Refused(f"a finding {identifier} already says: {old['message']!r}. Pass "
                          "--id NAME to keep both")
    document["findings"] = [f for f in document["findings"] if f["id"] != identifier] + [row]
    document["generated_at"] = _now()
    _save(contract, run_date, ADDED_FILE, document)
    return row


# -- what the contract itself lacks --------------------------------------------

def contract_findings(resolved) -> list[dict]:
    """Step ``contract``: empty role files, and ports the next level needs."""
    from . import doctor

    contract = resolved.contract
    out = []

    def add(catalog_id, kind, level, message, evidence):
        out.append({"id": "contract", "catalog_id": catalog_id, "kind": kind, "level": level,
                    "family": None, "state": "measured", "message": message,
                    "evidence": evidence})

    states = rolestate.states(contract)
    for role in ("local_rules", "facts", "approvals"):
        if states.get(role) != "template":
            continue
        evidence = contract.role_path(role).relative_to(contract.root).as_posix()
        if role == "approvals":
            add("PRC-07", "decision", "info", "paths.approvals: no approval record is written, "
                "so the engine asks before every external action", evidence)
        else:
            add("PRC-07", "harness", "warn", f"paths.{role}: {rolestate.EMPTY_MESSAGE}", evidence)
    upcoming = doctor.conformance(resolved)["next_level"]
    where = contract.path.relative_to(contract.root).as_posix()
    for port in ports.missing(contract):
        if f"C{port.level}" == upcoming:
            add("PRC-08", "harness", "warn", f"adapters.{port.name} is not declared: "
                f"{port.consequence}", f"{where} adapters.{port.name}")
    for name, message, evidence in (setup_gaps.run_history(contract)
                                    + setup_gaps.changes_history(contract)):
        add(None, "harness", "warn", message, evidence)
    return out


# -- collect -------------------------------------------------------------------

def _step_of_file(name: str, check: str) -> str:
    if check == "edge" or name == "edge.json":
        return "edge"
    if name == "market.json":
        return "market"
    if name == "geo-listings.json":
        return "offsite"
    for prefix, step in (("geo", "geo_access"), ("site", "site"), ("crawl", "site"),
                         ("stats", "tracking"), ("audit", "families"),
                         ("families", "families"), ("index-policy", "families"),
                         ("removal", "families")):
        if name.startswith(prefix):
            return step
    return "analysis"


def _source_of(name: str, check: str) -> str:
    if check == "edge":
        return "checks/edge.json"  # written by every audit run that holds the edge check
    return "checks/audit" if name == "audit.json" or name.startswith("audit.") else f"checks/{name}"


def _script_finding(contract, table: dict, raw: dict, step: str, source: str) -> dict | None:
    """One row of a check file as a register finding; None when it was not read."""
    if raw.get("state", "measured") not in READ_STATES or raw.get("level") not in LEVELS:
        return None
    check = str(raw.get("id") or "check").split(":")[0]
    catalog_id = raw.get("catalog_id")
    evidence = credentials.redact(str(raw.get("evidence") or "the contract"))
    message = credentials.redact(str(raw.get("message") or check))
    family = raw.get("family")
    if not family and evidence.startswith("http"):
        found = contract.family_for(evidence.split()[0])
        family = found.id if found else None
    identifier = finding_id(catalog_id or check, family, evidence_key(evidence),
                            _skeleton(message))
    kind = raw.get("kind") if raw.get("kind") in KINDS else \
        kind_of(table, catalog_id, check, step)
    row = {"id": identifier, "step": step, "kind": kind, "catalog_id": catalog_id,
           "level": raw["level"], "family": family, "state": raw.get("state", "measured"),
           "evidence": evidence, "message": message, "check": check, "source": source}
    if raw.get("owner_action"):
        row["owner_action"] = True
    return row


def _read_findings(contract, run_date: str) -> tuple[list[dict], dict[str, dict]]:
    """Every finding of the run, and its audit documents by file name."""
    table = kinds_table()
    folder = runstore.run_dir(contract, run_date)
    rows, audits = [], {}
    for path in sorted((folder / "checks").glob("*.json")):
        if path.name in ROUTINE_CHECKS:
            continue
        document = runstore.load_json(contract, run_date, f"checks/{path.name}")
        if not isinstance(document, dict) or not isinstance(document.get("findings"), list):
            continue
        if _source_of(path.name, "") == "checks/audit":
            audits[path.name] = document
        for raw in document["findings"]:
            check = str(raw.get("id") or "").split(":")[0]
            row = _script_finding(contract, table, raw, _step_of_file(path.name, check),
                                  _source_of(path.name, check))
            if row:
                rows.append(row)
    harness = runstore.load_json(contract, run_date, HARNESS_FILE) or {}
    for raw in harness.get("findings", []):
        row = _script_finding(contract, table, raw, "harness", HARNESS_FILE)
        if row:
            rows.append(row)
    for raw in (runstore.load_json(contract, run_date, CONTRACT_FILE) or {}).get("findings", []):
        row = _script_finding(contract, table, raw, "contract", CONTRACT_FILE)
        if row:
            rows.append(row)
    for raw in (runstore.load_json(contract, run_date, ADDED_FILE) or {}).get("findings", []):
        rows.append({**raw, "check": raw["step"], "source": ADDED_FILE})
    return rows, audits


def problem(row: dict) -> str:
    """What makes two findings one problem, besides family and kind.

    The catalog id, else the normalized message. Messages written by a person
    or naming a project file (harness) keep their numbers and quoted words.
    What the contract lacks is one problem per role or port, so the message.
    """
    if row.get("catalog_id") and row.get("source") != CONTRACT_FILE:
        return row["catalog_id"]
    message = str(row.get("message") or row.get("id") or "")
    if row.get("source") in (ADDED_FILE, HARNESS_FILE, CONTRACT_FILE):
        return " ".join(message.lower().split()).rstrip(".")
    return _skeleton(message).rstrip(".")


def _group_key(row: dict) -> tuple[str, str, str]:
    return problem(row), str(row.get("family") or ""), str(row.get("kind"))


_SOURCE_FIELDS = ("id", "step", "source", "check", "level", "message", "evidence")


def _sources(row: dict) -> list[dict]:
    return row.get("sources") or [{k: row[k] for k in _SOURCE_FIELDS if k in row}]


def _merge_rows(rows: list[dict]) -> list[dict]:
    """One row per problem, at its most severe level.

    The id comes from the problem itself, so it stays when the places it is seen
    at change; findings only added by reading keep the (first) id they were given.
    """
    groups: dict[tuple, list[dict]] = {}
    for row in rows:
        groups.setdefault(_group_key(row), []).append(row)
    found = []
    for key, members in groups.items():
        members.sort(key=lambda r: (LEVELS.index(r["level"]), STEP_NAMES.index(r["step"]),
                                    str(r.get("source")), r["message"], r["evidence"], r["id"]))
        row = dict(members[0])
        if all(m.get("source") == ADDED_FILE for m in members):
            row["id"] = min(m["id"] for m in members)
        else:
            row["id"] = finding_id(row.get("catalog_id") or "finding", row.get("family"), *key)
        sources: list[dict] = []
        for member in members:
            for source in _sources(member):
                if source not in sources:
                    sources.append(source)
        if len(sources) > 1:
            row["sources"] = sources
        found.append(row)
    return sorted(found, key=lambda r: (STEP_NAMES.index(r["step"]),
                                                 r["family"] or "", LEVELS.index(r["level"]),
                                                 r["id"]))


def _update_steps(contract, run_date: str, state: dict) -> dict:
    """The register's steps; a step with only failed readings becomes not_read."""
    out, changed = {}, False
    for step in STEPS:
        entry = state["steps"][step.name]
        usable, failed = outputs(contract, run_date, step)
        if failed and not usable and entry["status"] == "pending":
            entry.update(status="not_read", reason="; ".join(failed), auto=True)
            changed = True
        out[step.name] = {"status": entry["status"], "reason": entry["reason"], "files": usable}
    if changed and not state.get("finished_at"):
        _save(contract, run_date, STATE_FILE, state, "baseline")
    return out


def _read_again(contract, run_date: str, old: dict, steps: dict, audits: dict) -> bool:
    """Was everything that produced ``old`` read in this run? Only then is its absence news."""
    return all(_source_read_again(contract, run_date, {**old, **source}, steps, audits)
               for source in _sources(old))


def _source_read_again(contract, run_date: str, old: dict, steps: dict, audits: dict) -> bool:
    if steps.get(old["step"], {}).get("status") != "done":
        return False
    if old.get("catalog_id") in contract.disabled_checks:
        return False
    source = old.get("source")
    if source == "checks/audit":
        return any(old.get("check") in doc.get("checks_run", [])
                   and (doc.get("family") is None or old["family"] in (None, doc["family"]))
                   for doc in audits.values() if not doc.get("merged"))
    if source == "checks/market.json":  # written even when a check could not be judged
        document = runstore.load_json(contract, run_date, source) or {}
        return old.get("check") in document.get("checks_run", [])
    if source and source != ADDED_FILE:
        return (runstore.run_dir(contract, run_date) / source).is_file()
    return True


def _came_back(contract, findings: list[dict]) -> list[str]:
    """Verified items whose finding is in this register again; their rows are marked."""
    from . import actionplan  # actionplan imports this module

    verified = [i for i in actionplan.items(contract).values() if i["state"] == "verified"]
    out = []
    for row in findings:
        for item in verified:
            if actionplan._covers(item, row, problem(row)):
                row["status"] = "regressed"
                out.append(item["id"])
    return sorted(set(out), key=actionplan.number)


def _now_passes(contract, resolved_ids: list[str]) -> list[str]:
    """Shipped items whose findings are all resolved: a fix run may close them."""
    from . import actionplan

    return [i["id"] for i in actionplan.items(contract).values()
            if i["state"] == "shipped" and i.get("findings")
            and set(i["findings"]) <= set(resolved_ids)]


def collect(resolved, run_date: str) -> dict:
    """Build ``lists/findings.json`` from everything the run holds."""
    contract = resolved.contract
    state = load_state(contract, run_date)
    if state.get("finished_at"):
        return runstore.load_json(contract, run_date, REGISTER_FILE)
    _save(contract, run_date, CONTRACT_FILE,
          {"generated_at": _now(), "findings": contract_findings(resolved)})
    rows, audits = _read_findings(contract, run_date)
    steps = _update_steps(contract, run_date, state)
    findings = _merge_rows(rows)
    previous = state.get("previous_baseline")
    before = (runstore.load_json(contract, previous, REGISTER_FILE) or {}) if previous else {}
    old = {_group_key(f): f
           for f in [*before.get("unverified", []), *before.get("findings", [])]}
    current = {_group_key(f) for f in findings}
    # the id matches too: a finding added by reading may be reworded
    old_ids, current_ids = {f["id"] for f in old.values()}, {f["id"] for f in findings}
    for row in findings:
        known = _group_key(row) in old or row["id"] in old_ids
        row["status"] = "persisting" if known else "new"
    came_back, now_passes = [], []
    if state.get("kind") == "recheck":
        came_back = _came_back(contract, findings)
    resolved_ids, unverified = [], []
    for key, row in sorted(old.items(), key=lambda pair: pair[1]["id"]):
        if key in current or row["id"] in current_ids:
            continue
        if _read_again(contract, run_date, row, steps, audits):
            resolved_ids.append(row["id"])
        else:
            unverified.append({**row, "status": "persisting"})
    counts = {"by_kind": {}, "by_level": {}, "by_step": {}}
    for row in findings:
        for key, field in (("by_kind", "kind"), ("by_level", "level"), ("by_step", "step")):
            counts[key][row[field]] = counts[key].get(row[field], 0) + 1
    if state.get("kind") == "recheck":
        now_passes = _now_passes(contract, resolved_ids)
    register = {"generated_at": _now(), "run_date": run_date, "previous": previous,
                "kind": state.get("kind", "first"), "came_back": came_back,
                "now_passes": now_passes,
                "steps": steps, "findings": findings, "resolved": resolved_ids,
                "unverified": unverified, "counts": counts}
    _save(contract, run_date, REGISTER_FILE, register, "findings-register")
    return register


def status(contract, run_date: str) -> dict:
    state = load_state(contract, run_date)
    register = runstore.load_json(contract, run_date, REGISTER_FILE)
    return {"run_date": run_date, "finished_at": state.get("finished_at"),
            "previous_baseline": state.get("previous_baseline"),
            "unattended": state["unattended"], "steps": state["steps"],
            "pending": [n for n in STEP_NAMES if state["steps"][n]["status"] == "pending"],
            "counts": register["counts"] if register else None,
            "collected_at": register["generated_at"] if register else None}


def dump(value) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False)
