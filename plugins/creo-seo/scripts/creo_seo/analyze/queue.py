"""Candidate work items for the change phase: who is eligible, and in what order.

Order uses only the plan's fields: opportunity x confidence x ICP fit over
effort in days. An item without those numbers keeps its input place after the
ordered ones. Eligibility is enforced here: a held family, a catalog id ruled
out in the local rules or disabled in the contract, an undeclared capability,
a fix accepted, in work or settling on the family,
an open alarm the item does not address, and in stage recovery the stop
condition after two ranking updates without movement.
"""

from __future__ import annotations

import re
from datetime import timedelta
from urllib.parse import urljoin

from .. import actionplan, catalog, live, market, run_record, runstore, verdict
from ..collectors import parse_day
from . import ESTIMATED, NOT_READ, declared, estimated, item, known, loss, result, tidy, windows

CATALOG_ID = re.compile(r"\b[A-Z]{3}-\d{2}\b")
RULED_OUT_HEADING = "measured or ruled out"
FIELDS = ("family", "kind", "evidence", "direction", "effort_days")
MOVEMENT_COLUMNS = ("google_clicks_7d", "google_impressions_7d")


class QueueError(ValueError):
    """The candidate list cannot be used (usage error)."""


def ruled_out(contract) -> dict[str, str]:
    """Catalog ids named under "Measured or ruled out here", with their line."""
    path = contract.role_path("local_rules")
    if path is None or not path.is_file():
        return {}
    found, inside = {}, False
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("#"):
            inside = RULED_OUT_HEADING in line.lower()
        elif inside:
            for ident in CATALOG_ID.findall(line):
                found.setdefault(ident, line.strip(" -"))
    return found


def _record_rows(contract, run_date: str) -> list[dict]:
    path = contract.role_path("run_record")
    if path is None or not path.is_file():
        return []
    return [r for r in run_record.read(path) if r.get("run_date", "") <= run_date]


def _series(rows: list[dict], column: str) -> list[tuple]:
    out = []
    for row in rows:
        day = parse_day(row.get("google_data_date"))
        if day and row.get(column):
            out.append((day, float(row[column])))
    return out


def stop_condition(resolved, run_date: str) -> dict:
    """Stage recovery: two ended ranking updates in a row without upward movement.

    Movement: the first run-record week whose data date is a week or more after
    the update ended, against the last week before it started. It counts when a
    rise in clicks or impressions exceeds the normal weekly swing (else
    ``verdict_min_effect``). A week that is missing leaves the answer unknown.
    """
    contract = resolved.contract
    if contract.stage != "recovery":
        return {"state": "not_applicable", "fired": False, "updates": []}
    updates, ref = loss.ranking_updates(contract, run_date)
    if updates is None:
        return {"state": "unknown", "fired": False, "updates": [],
                "reason": "ranking updates were not read"}
    rows = _record_rows(contract, run_date)
    today = parse_day(run_date)
    ended = sorted((u for u in updates if parse_day(u.get("end"))
                    and parse_day(u["end"]) + timedelta(days=7) <= today),
                   key=lambda u: u["end"], reverse=True)[:2]
    judged = []
    for update in ended:
        moved = None
        for column in MOVEMENT_COLUMNS:
            series = _series(rows, column)
            before = [v for d, v in series if d < parse_day(update["start"])]
            after = [v for d, v in series if d >= parse_day(update["end"]) + timedelta(days=7)]
            if not before or not after or not before[-1]:
                continue
            threshold = verdict.swing(before) or resolved.effective["policy"]["verdict_min_effect"]
            moved = bool(moved) or (after[0] - before[-1]) / before[-1] > threshold
        judged.append({"name": update["name"], "end": update["end"], "moved": moved})
    if len(judged) < 2:
        state = "not_met"
    elif any(j["moved"] for j in judged):
        state = "not_met"
    elif any(j["moved"] is None for j in judged):
        state = "unknown"
    else:
        state = "met"
    return {"state": state, "fired": state == "met", "updates": judged, "evidence": [ref, "run record"],
            "action": "return the decision to the owner" if state == "met" else None}


def _needs(contract, candidate: dict, entries: dict) -> list[str]:
    """Capabilities and ports the item needs and the contract does not declare."""
    missing = [n for n in candidate.get("needs") or []
               if not (declared(contract, n) or catalog.declared(contract, n))]
    entry = entries.get(candidate.get("catalog_id"))
    if entry:
        missing += [n for n in entry.needs if not (n == "algorithm_updates" or declared(contract, n)
                    or catalog.declared(contract, n)) and n not in missing]
    return missing


def _opportunity(candidate: dict, stored: dict | None) -> tuple[float | None, str | None]:
    """The item's own number, else the stored opportunity list of this run."""
    if isinstance(candidate.get("opportunity"), (int, float)):
        return candidate["opportunity"], "caller"
    if not stored:
        return None, None
    if candidate.get("page"):
        found = [e for e in stored["items"] if e["page"] == candidate["page"]]
    else:
        found = [e for e in stored["items"] if e["family"] == candidate.get("family")]
    values = [known(e["opportunity"]) for e in found if known(e["opportunity"]) is not None]
    return (tidy(sum(values)), "lists/opportunity.json") if values else (None, None)


def _check(candidates) -> list[dict]:
    if not isinstance(candidates, list) or not all(isinstance(c, dict) for c in candidates):
        raise QueueError("the file must hold a JSON list of objects")
    for number, candidate in enumerate(candidates, 1):
        for name in ("family", "kind", "evidence", "direction"):
            if not str(candidate.get(name) or "").strip():
                raise QueueError(f"item {number}: {name} is required")
        if candidate["direction"] not in verdict.DIRECTIONS:
            raise QueueError(f"item {number}: direction must be one of "
                             + ", ".join(verdict.DIRECTIONS))
    return candidates


def build(resolved, run_date: str, today: str, candidates) -> dict:
    contract = resolved.contract
    candidates = _check(candidates)
    entries = {e.id: e for e in catalog.load()[0]}
    rules = ruled_out(contract)
    alarms = (runstore.load_json(contract, run_date, "checks/alarms.json") or {}).get("open", [])
    gate = verdict.gate(resolved, today=today)
    stop = stop_condition(resolved, run_date)
    stored = runstore.load_json(contract, run_date, "lists/opportunity.json")
    known_families = {f.id for f in contract.families}
    support = market.support(contract, run_date)

    # Advice only: accepted items do not block ``verdict.gate``.
    accepted = {i["family"] for i in actionplan.items(contract).values()
                if i["state"] == "accepted" and i.get("family") and not i.get("owner_action")}

    items = []
    for number, candidate in enumerate(candidates, 1):
        family, ident = candidate["family"], candidate.get("catalog_id")
        reasons = []
        if known_families and family not in known_families:
            reasons.append(f"unknown family {family}")
        if family in gate["families_on_hold"]:
            reasons.append(f"family {family} is on hold until {gate['families_on_hold'][family]}")
        if family in gate["fix_holds"]:
            reasons.append(gate["fix_holds"][family])
        if family in accepted:
            reasons.append(f"family {family} has accepted fixes: ship them first")
        if ident in rules:
            reasons.append(f"{ident} is measured or ruled out in the local rules: {rules[ident]}")
        if ident in contract.disabled_checks:
            reasons.append(f"{ident} is disabled in the contract: {contract.disabled_checks[ident]}")
        missing = _needs(contract, candidate, entries)
        if missing:
            reasons.append("capability not declared: " + ", ".join(missing))
        if alarms and candidate.get("addresses") not in alarms:
            reasons.append("open alarm(s) " + ", ".join(alarms) + ": only a change that "
                           "addresses one is allowed")
        if stop["fired"]:
            reasons.append("recovery stop condition: two ranking updates without movement; "
                           "the decision returns to the owner")
        value, source = _opportunity(candidate, stored)
        effort = candidate.get("effort_days")
        effort = effort if isinstance(effort, (int, float)) and effort > 0 else None
        notes = []
        factors = {}
        for name in ("confidence", "icp_fit"):
            given = candidate.get(name)
            factors[name] = given if isinstance(given, (int, float)) else 1
            if not isinstance(given, (int, float)):
                notes.append(f"{name} not supplied: 1 used")
        cannot = [label for label, found in (("opportunity", value), ("effort in days", effort))
                  if found is None]
        priority = None if cannot else tidy(value * factors["confidence"] * factors["icp_fit"]
                                            / effort)
        extra = {}
        volume = support["gap_volume"].get(family)
        if volume is not None:
            extra["gap_volume"] = estimated(volume, "keyword gap of the family, market data "
                                                    "estimate")
        page = candidate.get("page")
        links = None
        if page:
            links = support["linking_domains"].get(live.canonical_form(
                urljoin(contract.url.rstrip("/") + "/", page)))
        if links is not None:
            extra["linking_domains"] = estimated(links, "market data estimate")
        items.append(item(
            f"queue:{number}", state=ESTIMATED if priority is not None else NOT_READ, **extra,
            catalog_id=ident, evidence=candidate["evidence"], family=family,
            kind=candidate["kind"], direction=candidate["direction"],
            statement=candidate.get("statement"), eligible=not reasons, reasons=reasons,
            opportunity={"value": value, "source": source}, effort_days=effort,
            confidence=factors["confidence"], icp_fit=factors["icp_fit"],
            priority={"value": priority, "state": ESTIMATED} if priority is not None else
            {"value": None, "state": NOT_READ, "reason": "cannot rank: " + ", ".join(cannot)},
            notes=notes))
    items.sort(key=lambda e: (not e["eligible"], e["priority"]["value"] is None,
                              -(e["priority"]["value"] or 0),
                              -((e.get("gap_volume") or {}).get("value") or 0),
                              -((e.get("linking_domains") or {}).get("value") or 0),
                              int(e["id"].split(":")[1])))
    return result("queue", run_date, state=ESTIMATED, items=items, stop_condition=stop,
                  run_gate={"change_allowed": gate["change_allowed"], "reasons": gate["reasons"]},
                  open_alarms=alarms,
                  windows_note="order: priority where the numbers exist, else input order")
