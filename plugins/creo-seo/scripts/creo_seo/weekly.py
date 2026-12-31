"""The script side of the weekly run: start, alarms, gate, record, finish, status.

The rules held here: ``gate`` records, for the run and per family, whether a
change is allowed, and ``changes open`` obeys it; a failed doctor stops the run; a paused run writes one
paused row and nothing else besides plan.json; one row per run date; the row
says measure_only when the change phase was stopped; a run is finished only
when its row is valid, its changes are complete and its report exists.
"""

from __future__ import annotations

from datetime import date, timedelta

from . import (alarms, approvals, doctor, envelope, minischema, ports, readonly, market, run_record,
               runstore, sources)
from .contract import CAPABILITIES, Contract

LATE_AFTER_DAYS = 9
# Adapter ports that are not capabilities: `data pull` does not read them.
OWN_PORTS = ("family_counts", "live_check")
CHANGE_FIELDS = ("family", "statement", "metric", "grade_on", "evidence", "hold_until")
FIX_FIELDS = ("family", "statement", "check", "items", "grade_on", "hold_until")
REPORT = "report.md"


class Stopped(Exception):
    """The run cannot continue; `failed` lists why."""

    def __init__(self, message: str, failed: list | None = None):
        self.failed = failed or []
        super().__init__(message)


def _record_path(contract: Contract):
    path = contract.role_path("run_record")
    if path is None:
        raise Stopped("the contract does not map paths.run_record")
    return path


def _rows(contract: Contract) -> list[dict]:
    path = _record_path(contract)
    return run_record.read(path) if path.is_file() else []


def _row_for(contract: Contract, today: str) -> dict | None:
    return next((r for r in _rows(contract) if r.get("run_date") == today), None)


def is_paused(contract: Contract) -> bool:
    return bool(contract.schedule.get("paused"))


def previous_measured(contract: Contract, today: str) -> dict | None:
    """The latest earlier row that carries measurements."""
    earlier = [r for r in _rows(contract)
               if r.get("run_date", "") < today and r.get("run_state") != "paused"]
    return earlier[-1] if earlier else None


# -- start -------------------------------------------------------------------

def _reading_entry(contract: Contract, capability: str, source: dict | None) -> dict:
    built_in = capability == "algorithm_updates" and source is None
    access = (source or {}).get("access") or ("built in" if built_in else "command")
    pull = f"creo_seo.py data pull {capability}"
    if source is None and not built_in:
        how, use = "adapter", (f"declare sources.{capability} in the contract, then: {pull}")
    elif access in ("browser", "mcp", "export"):
        how = "agent"
        use = (f"follow {sources.recipe_for(contract, capability) or sources.CONNECTED}, then: "
               f"creo_seo.py data ingest {capability} --file <record>")
    elif access == "csv":
        how, use = "owner_file", f"the owner drops the export into the run folder, then: {pull}"
    elif access == "command":
        how, use = "adapter", pull
    elif access == "provider":
        how, use = "script", "read by the prompt panel workflow"
    else:
        how, use = "script", pull
    return {"capability": capability, "access": access, "how": how, "use": use}


MARKET_USE = ("creo_seo.py market plan --routine weekly: at most once a week and within the units cap, then "
              "data ingest; estimates, never part of the verdict")


def reading_plan(contract: Contract) -> tuple[list[dict], list[str]]:
    """(how each declared capability and port is read, capabilities not declared)."""
    entries, missing = [], []
    for capability in CAPABILITIES:
        source = contract.source(capability)
        built_in = capability == "algorithm_updates" and source is None
        if capability.startswith("market_"):
            # Third-party estimates: only what changes weekly is refreshed here; an
            # undeclared one is no gap of the run.
            if capability in market.WEEKLY and run_record.declared(contract, capability):
                command = source["access"] == "command"
                entries.append({"capability": capability, "access": source["access"],
                                "how": "adapter" if command else "agent",
                                "use": f"creo_seo.py data pull {capability}" if command
                                else MARKET_USE})
            continue
        if built_in or run_record.declared(contract, capability):
            entries.append(_reading_entry(contract, capability, source))
        else:
            missing.append(capability)
    for port in OWN_PORTS:
        if contract.adapter(port):
            entries.append({"capability": port, "access": "command", "how": "adapter",
                            "use": "creo_seo.py weekly adapters"})
    return entries, missing


# -- adapter ports -----------------------------------------------------------

def _listed(contract: Contract, rows: list[dict]) -> dict[str, dict]:
    """listed.<family>, summed over locales; a missing count is not_read."""
    summary = {}
    for family in contract.families:
        counts = [r.get("listed") for r in rows if r.get("family") == family.id]
        usable = counts and all(isinstance(c, int) and not isinstance(c, bool) for c in counts)
        summary[f"listed.{family.id}"] = (
            envelope.value(sum(counts)) if usable else
            envelope.value(None, "not_read", reason="family_counts gave no count"))
    return summary


def pull_adapters(resolved, today: str) -> list[dict]:
    """Run the live_check and family_counts adapters and store their readings."""
    contract = resolved.contract
    if is_paused(contract):
        return []
    end = date.fromisoformat(today) - timedelta(days=1)
    window = {"from": (end - timedelta(days=6)).isoformat(), "to": end.isoformat()}
    done = []
    for port in OWN_PORTS:
        command = contract.adapter(port)
        if not command:
            continue
        try:
            env = envelope.run_adapter(command, port, ["--from", window["from"], "--to", window["to"]],
                                       cwd=contract.root)
        except envelope.AdapterError as exc:
            env = envelope.make(port, [], status="unavailable", reason=str(exc),
                                source=f"adapters.{port}", access="command", window=window)
        if port == "family_counts" and env["status"] != "unavailable":
            env["summary"] = _listed(contract, env["rows"])
        runstore.save_reading(contract, today, port, env, replace=True)
        done.append({"port": port, "status": env["status"], "reason": env.get("reason")})
    return done


def _due(resolved, today: str) -> list[dict]:
    from . import verdict
    return verdict.due(resolved, today)


def start(resolved, today: str, *, unattended: bool = False) -> dict:
    """Run doctor, look at the pause state and the record, write and return the plan.

    A later start without ``unattended`` never clears the mark of this run date,
    so a forgotten flag cannot open a session permission (runstore.unattended
    says how long the mark counts).
    """
    contract = resolved.contract
    checks = doctor.run(resolved, extra={"today": today})
    failed = [c for c in checks if c.status == "fail"]
    if failed:
        raise Stopped("doctor failed; the run stops here", failed)
    paused = is_paused(contract)
    dates = [r.get("run_date", "") for r in _rows(contract)]
    previous = max((d for d in dates if d < today), default=None) \
        or runstore.previous_run(contract, today)
    late = None
    if previous:
        age = (date.fromisoformat(today) - date.fromisoformat(previous)).days
        late = age - 7 if age > LATE_AFTER_DAYS else None
    entries, missing = reading_plan(contract)
    reason = None
    if paused:
        reason = (f"{contract.schedule.get('paused_reason')} "
                  f"(since {contract.schedule.get('paused_date')})")
    plan = {
        "run_date": today,
        "engine_version": resolved.engine_version,
        "run_state": "paused" if paused else "full",
        "paused_reason": reason,
        "repeat": today in dates,
        **runstore.unattended_mark(contract, today, "plan.json", unattended),
        "late_by_days": late,
        "previous_run": previous,
        "due": [] if paused else _due(resolved, today),
        "readings": [] if paused else entries,
        "not_declared": missing,
        "unread_ports": [] if paused else ports.unread(contract, "weekly"),
        "report": str(runstore.run_dir(contract, today) / REPORT),
        "warnings": [f"{c.id}: {c.message}" for c in checks if c.status == "warn"],
    }
    if readonly.mark(resolved, today, plan) and not paused:
        plan["run_state"] = "measure_only"
    broken = minischema.errors(minischema.validate(plan, minischema.load_schema("run-plan")))
    if broken:
        raise Stopped("the plan does not match its schema: "
                      + "; ".join(f"{p.path}: {p.message}" for p in broken))
    runstore.save_json(contract, today, "plan.json", plan)
    return plan


# -- alarms and gate ---------------------------------------------------------

def _open_ids(results: list[dict], previous: dict | None) -> list[str]:
    """Open alarms, plus those open last time that cannot be judged now."""
    before = set(((previous or {}).get("alarms") or "").replace(";", " ").split())
    return [r["id"] for r in results
            if r["state"] == "open" or (r["state"] == "unknown" and r["id"] in before)]


def _measure(resolved, today: str, overrides: dict | None = None) -> tuple[dict, list, list]:
    """(row built from the readings, alarm results, open alarm ids); writes nothing."""
    contract = resolved.contract
    row = run_record.build_row(contract, today, resolved, overrides)
    previous = previous_measured(contract, today)
    results = alarms.evaluate(resolved, row, previous,
                              runstore.list_readings(contract, today))
    return row, results, _open_ids(results, previous)


def check_alarms(resolved, today: str) -> dict:
    contract = resolved.contract
    if is_paused(contract):
        return {"run_date": today, "paused": True, "alarms": [], "open": []}
    _, results, open_ids = _measure(resolved, today)
    document = {"run_date": today, "paused": False, "alarms": results, "open": open_ids}
    runstore.save_json(contract, today, "checks/alarms.json", document)
    return document


def gate(resolved, today: str, *, family: str | None = None, addresses: str | None = None,
         metric: str | None = None, previous_request_open: bool = False,
         updates: list[dict] | None = None, reset: bool = False,
         change_class: str = "experiment") -> dict:
    """verdict.gate with this run's alarms, plus the automatic stops of the change phase.

    ``checks/gate.json`` also holds ``phase_allowed`` (the run as a whole) and
    ``families`` (each family), which ``changes open`` requires.

    The stops are sticky inside one run date: what an earlier call recorded in
    ``checks/gate.json`` under ``inputs`` still holds unless this call gives it
    again or passes ``reset``, so a forgotten flag cannot remove a stop.

    The file answers for both classes of change (``fix`` holds the fix side);
    ``change_class`` picks which one is returned. A fix is not stopped by the
    recovery stop or an unread baseline.
    """
    contract = resolved.contract
    if is_paused(contract):
        return {"change_allowed": False, "run_state": "paused", "class": change_class,
                "reasons": [f"schedule.paused: {contract.schedule.get('paused_reason')}"],
                "open_alarms": []}
    from . import verdict
    earlier = {} if reset else (runstore.load_json(contract, today, "checks/gate.json")
                                or {}).get("inputs") or {}
    previous_request_open = previous_request_open or bool(earlier.get("previous_request_open"))
    updates = earlier.get("updates") if updates is None else updates
    addresses = addresses or earlier.get("addresses")
    fix = change_class == "fix"
    fix_family = family if fix else None
    if fix:
        family, metric = None, None
    row, results, open_ids = _measure(resolved, today)
    runstore.save_json(contract, today, "checks/alarms.json",
                       {"run_date": today, "paused": False, "alarms": results, "open": open_ids})

    def live(name: str | None, column: str | None = None) -> dict:
        return verdict.gate(resolved, today=today, family=name, open_alarms=open_ids,
                            addresses=addresses, metric=column)

    records = verdict.changes(resolved)
    recovery = verdict.recovery_stop(resolved, records, updates, today)
    stops = []
    if previous_request_open:
        stops.append("the pull request or landing request of the previous run is still open")
    fix_stops = list(stops)

    def live_fix(name: str | None) -> dict:
        found = verdict.gate(resolved, today=today, family=name, open_alarms=open_ids,
                             addresses=addresses, change_class="fix")
        reasons = found["reasons"] + fix_stops
        if fix_stops:
            found.update(change_allowed=False, reasons=reasons,
                         run_state="paused" if found["run_state"] == "paused" else "measure_only")
        return found

    fix_phase = live_fix(None)["reasons"]
    fix_families = {}
    for item in contract.families:
        found = live_fix(item.id)
        fix_families[item.id] = {"change_allowed": found["change_allowed"],
                                 "reasons": found["reasons"]}
    if metric:
        if metric not in row:
            raise run_record.RecordError(f"unknown metric column {metric!r}")
        if not row[metric]:
            stops.append(f"the baseline {metric} could not be read this run")
    if recovery["state"] == "stopped":
        stops.append(recovery["detail"])
    answer = dict(live(family, metric))
    if stops:
        answer.update(change_allowed=False, run_state="measure_only",
                      reasons=answer["reasons"] + stops)
    phase = live(None)["reasons"] + stops
    families = {}
    for item in contract.families:
        reasons = live(item.id)["reasons"] + stops
        families[item.id] = {"change_allowed": not reasons, "reasons": reasons,
                             "stopped_metrics": sorted(verdict.failed_twice(records, item.id))}
    answer.update(run_date=today, open_alarms=open_ids, phase_allowed=not phase,
                  phase_reasons=phase, families=families, recovery=recovery,
                  unread=sorted(run_record.parse_not_read(row.get("not_read", ""))),
                  fix={"phase_allowed": not fix_phase, "phase_reasons": fix_phase,
                       "families": fix_families},
                  inputs={"previous_request_open": previous_request_open, "updates": updates,
                          "addresses": addresses})
    runstore.save_json(contract, today, "checks/gate.json", answer)
    if not fix:
        return answer
    found = live_fix(fix_family)
    found["due"] = [c["id"] for c in found["due"]]
    return {**found, "run_date": today, "open_alarms": open_ids,
            "phase_allowed": not fix_phase, "phase_reasons": fix_phase,
            "families": {name: {**entry, "stopped_metrics": []}
                         for name, entry in fix_families.items()}}


# -- record ------------------------------------------------------------------

def _opened_today(contract: Contract, today: str) -> list[dict]:
    from . import ledgers
    return [r for r in ledgers.current(ledgers.path(contract, "changes")).values()
            if r.get("opened") == today]


def _run_state(resolved, today: str, wanted: str | None) -> str:
    """paused when the schedule says so; measure_only when the change phase was stopped."""
    contract = resolved.contract
    if is_paused(contract):
        if wanted not in (None, "paused"):
            raise run_record.RecordError("the schedule is paused: only a paused row can be written")
        return "paused"
    if wanted == "paused":
        return wanted
    opened = _opened_today(contract, today)
    saved = runstore.load_json(contract, today, "checks/gate.json")
    if saved is None and not opened:
        saved = gate(resolved, today)
    stopped = not opened and saved is not None and saved.get("run_state") == "measure_only"
    if stopped and wanted == "full":
        raise run_record.RecordError("the gate stopped the change phase: the row is measure_only")
    return wanted or ("measure_only" if stopped else "full")


def record(resolved, today: str, *, overrides: dict | None = None, state: str | None = None,
           dry_run: bool = False) -> dict:
    """Build, check and append the row of this run."""
    contract = resolved.contract
    path = _record_path(contract)
    overrides = dict(overrides or {})
    if dry_run and state is None and not is_paused(contract):
        saved = runstore.load_json(contract, today, "checks/gate.json") or {}
        run_state = saved.get("run_state", "full")
    else:
        run_state = _run_state(resolved, today, state)
    overrides["run_state"] = run_state
    if run_state == "paused":
        row = run_record.build_row(contract, today, resolved, overrides)
    else:
        row, results, open_ids = _measure(resolved, today, overrides)
        if "alarms" not in overrides:
            row["alarms"] = ";".join(open_ids) or "none"
            unknown = [r["id"] for r in results if r["state"] == "unknown"]
            if unknown:
                note = "alarms not evaluated: " + " ".join(unknown)
                row["notes"] = ", ".join(filter(None, [row["notes"], note]))
    refused = run_record.check_append(path, row, contract)
    if not dry_run and not refused:
        run_record.append(path, row, contract)
    return {"row": row, "path": str(path), "refused": refused,
            "fix_batch": fix_batch(contract, today),
            "written": not dry_run and not refused}


def fix_batch(contract: Contract, today: str) -> dict | None:
    """The fix batch opened in this run, for the output of record and status."""
    if contract.role_path("ledgers_dir") is None:
        return None
    from . import verdict
    for change in _opened_today(contract, today):
        if verdict.is_fix(change):
            return {"id": change["id"], "family": change.get("family"),
                    "items": change.get("items", []), "state": verdict.state_of(change)}
    return None


# -- finish and status -------------------------------------------------------

def _change_gaps(change: dict) -> list[str]:
    from . import verdict
    if verdict.is_fix(change):
        return [name for name in FIX_FIELDS if not change.get(name)]
    gaps = [name for name in CHANGE_FIELDS if not change.get(name)]
    if not (change.get("predicted") or {}).get("direction"):
        gaps.append("predicted.direction")
    return gaps


def finish(resolved, today: str) -> list[str]:
    """What is still missing before the run is finished; empty when nothing is."""
    contract = resolved.contract
    path = _record_path(contract)
    row = _row_for(contract, today)
    if row is None:
        return [f"the run record has no row for {today}; run: weekly record"]
    problems = [f"run record {p.path}: {p.message}"
                for p in run_record.validate(path, contract, strict_latest=False)
                if p.level == "error"]
    problems += [f"today's {p.path}: {p.message}" for p in run_record.row_problems(row, contract)]
    if row.get("run_state") == "paused":
        return problems
    if is_paused(contract):
        problems.append("the schedule is paused but the row of this run is not a paused row")
    for change in _opened_today(contract, today):
        if runstore.load_json(contract, today, "checks/gate.json") is None:
            problems.append(f"change {change.get('id')} was opened but checks/gate.json is "
                            "missing; run: weekly gate")
        gaps = _change_gaps(change)
        if gaps:
            problems.append(f"change {change.get('id')} lacks: {', '.join(gaps)}")
        if change.get("id") not in row.get("change_id", "").split():
            problems.append(f"change {change.get('id')} is not in today's row; "
                            "open changes before weekly record")
    report = runstore.run_dir(contract, today) / REPORT
    if not report.is_file() or not report.read_text(encoding="utf-8", errors="replace").strip():
        problems.append(f"the report is missing or empty: {report}")
    return problems


def status(resolved, today: str) -> dict:
    contract = resolved.contract
    rows = _rows(contract)
    folder = runstore.run_dir(contract, today)
    last = rows[-1] if rows else None
    return {
        "run_date": today,
        "unattended": approvals.unattended_run(resolved, today),
        "paused": is_paused(contract),
        "paused_reason": contract.schedule.get("paused_reason") if is_paused(contract) else None,
        "last_run": {"run_date": last.get("run_date"), "run_state": last.get("run_state")}
        if last else None,
        "row_today": _row_for(contract, today) is not None,
        "run_folder": str(folder),
        "fix_batch": fix_batch(contract, today),
        "plan": (folder / "plan.json").is_file(),
        "readings": sorted(runstore.list_readings(contract, today)),
        "report": (folder / REPORT).is_file(),
    }
