"""The action plan (Plan 1): the action-items ledger and its rendered block.

Rules enforced here: the ledger is append-only and the latest line per id is the
current one; a state moves only along TRANSITIONS; an item is accepted only with
the owner's words and never in an unattended run; the engine never moves an
owner item past accepted by itself; dropped and failed need a reason; the
rendered block is the only part of the plan file the engine writes.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path

from . import approvals, baseline, catalog, checks, credentials, ledgers, readonly, runstore

LEDGER = "action-items"
TEMPLATE = Path(__file__).resolve().parents[2] / "templates" / "ACTION-PLAN.md"
KINDS = ("code", "edge", "console", "schedule", "content", "offsite", "tracking", "harness",
         "decision")
ADVICE = ("do", "later", "drop")
STATES = ("proposed", "accepted", "in_progress", "shipped", "verified", "failed", "dropped")
OPEN_STATES = ("accepted", "in_progress", "shipped", "failed")
COMMITTED_STATES = (*OPEN_STATES, "verified")
TRANSITIONS = {
    "proposed": ("accepted", "dropped"),
    "accepted": ("in_progress", "dropped", "verified"),
    "in_progress": ("shipped", "accepted", "failed"),
    "shipped": ("verified", "failed"),
    "failed": ("accepted", "dropped"),
    "verified": (),
    "dropped": (),
}
START = "<!-- creo:action-plan:start -->"
END = "<!-- creo:action-plan:end -->"
REGISTER = "lists/findings.json"
ADDED = "lists/findings-added.json"
DEFAULT_FIXES_PER_BATCH = 10
_OWNER_KINDS = ("edge", "decision")
# Console work on the never list: only the owner can do it.
_CONSOLE_FLOOR = re.compile(
    r"verif|ownership|propert|remov|crawl.?(rate|setting)|\buser|site move|change of address|"
    r"disavow|sign.?in|log.?in|terms|captcha", re.IGNORECASE)


class ActionPlanError(Exception):
    """A request that cannot be carried out. ``code`` is the exit code."""

    def __init__(self, message: str, code: int = 1):
        self.code = code
        super().__init__(message)


def number(item_id: str) -> int:
    tail = item_id.rpartition("-")[2]
    return int(tail) if tail.isdigit() else 0


def sort_key(item: dict):
    """Working order: batch (none last), then order (none last), then id."""
    batch, order = item.get("batch"), item.get("order")
    return (batch is None, batch or 0, order is None, order or 0, number(item["id"]))


# -- reading -----------------------------------------------------------------

def items(contract) -> dict[str, dict]:
    """The current line per id; empty without a ledgers folder or a ledger."""
    if contract.role_path("ledgers_dir") is None:
        return {}
    return ledgers.current(ledgers.path(contract, LEDGER))


def open_items(contract, family: str | None = None) -> list[dict]:
    """Accepted, in_progress, shipped and failed items, in working order."""
    found = [i for i in items(contract).values()
             if i["state"] in OPEN_STATES and (family is None or i.get("family") == family)]
    return sorted(found, key=sort_key)


def phase(contract) -> str:
    """"preparing" while an accepted item is neither verified nor dropped."""
    return "preparing" if open_items(contract) else "operating"


def progress(contract) -> dict:
    """Counts by state and by kind, and the phase."""
    current = list(items(contract).values())
    by_state = {state: 0 for state in STATES}
    by_kind: dict[str, dict] = {}
    for item in current:
        by_state[item["state"]] += 1
        counts = by_kind.setdefault(item["kind"], {"total": 0})
        counts["total"] += 1
        counts[item["state"]] = counts.get(item["state"], 0) + 1
    return {
        "phase": "preparing" if any(by_state[s] for s in OPEN_STATES) else "operating",
        "total": len(current),
        "accepted": sum(by_state[s] for s in COMMITTED_STATES),
        "verified": by_state["verified"],
        "waiting_for_owner": len(waiting_for_owner(current)),
        "by_state": by_state,
        "by_kind": {kind: by_kind[kind] for kind in KINDS if kind in by_kind},
    }


def waiting_for_owner(current: list[dict]) -> list[dict]:
    """Items only the owner can do, accepted and not finished."""
    return sorted((i for i in current if i.get("owner_action") and i["state"] in OPEN_STATES),
                  key=sort_key)


def next_batch(contract) -> dict:
    """The next fix batch: lowest batch number, one family unless fix_scope is site."""
    current = list(items(contract).values())
    limit = contract.policy("fixes_per_batch", DEFAULT_FIXES_PER_BATCH)
    scope = contract.policy("fix_scope", "family")
    ready = sorted((i for i in current if i["state"] == "accepted" and not i.get("owner_action")),
                   key=sort_key)
    batch = ready[0].get("batch") if ready else None
    family = None
    chosen = [i for i in ready if i.get("batch") == batch]
    if chosen and scope == "family":
        family = chosen[0].get("family")
        chosen = [i for i in chosen if i.get("family") == family]
    return {"batch": batch, "family": family, "scope": scope, "limit": limit,
            "items": chosen[:limit], "waiting_for_owner": waiting_for_owner(current)}


# -- writing -----------------------------------------------------------------

def _stamp(today: str) -> str:
    runstore.check_date(today)
    return f"{today}T{datetime.now(timezone.utc):%H:%M:%S}Z"


def _ledger(contract) -> Path:
    return ledgers.path(contract, LEDGER)


def _refusal(resolved, item: dict, state: str, today: str, note: str,
             reason: str | None) -> str | None:
    """Why this item may not move to this state, or None."""
    old, name = item["state"], item["id"]
    if state not in TRANSITIONS[old]:
        allowed = ", ".join(TRANSITIONS[old]) or "none: it is final"
        return f"{name}: {old} -> {state} is not allowed (from {old}: {allowed})"
    if state in ("dropped", "failed") and not (reason or "").strip():
        return f"{name}: {state} needs a reason"
    if item.get("owner_action"):
        if state == "in_progress":
            return f"{name}: only the owner can do this item; the engine never starts it"
    elif old == "accepted" and state == "verified" and item["kind"] != "console":
        return f"{name}: accepted -> verified is for owner items; this one ships as a fix first"
    owner_word_needed = state == "accepted" and old in ("proposed", "failed")
    if owner_word_needed and readonly.declared(resolved.contract) is True:
        from . import ops  # ops imports this module

        if not ops.last_baseline(resolved.contract, today):
            return f"{name}: accept after the baseline is finished"
    if owner_word_needed or (item.get("owner_action") and state == "verified"):
        if not note.strip():
            need = "the owner's words" if owner_word_needed else "a note saying what was checked"
            return f"{name}: {state} needs {need}"
        if approvals.unattended_run(resolved, today):
            return f"{name}: an unattended run never marks an item {state} here"
    return None


def set_state(resolved, ids: list[str], state: str, *, today: str, change_id: str | None = None,
              note: str = "", reason: str | None = None) -> list[dict]:
    """Move items to ``state``; all are checked before the first line is added."""
    if state not in STATES:
        raise ActionPlanError(f"unknown state {state!r}; expected one of: {', '.join(STATES)}", 2)
    contract = resolved.contract
    path = _ledger(contract)
    with ledgers.locked(path.parent):
        current = ledgers.current(path)
        unknown = [i for i in ids if i not in current]
        if unknown:
            raise ActionPlanError(f"no action item: {', '.join(unknown)}", 2)
        records = []
        for item_id in dict.fromkeys(ids):
            item = current[item_id]
            refusal = _refusal(resolved, item, state, today, note, reason)
            if refusal:
                raise ActionPlanError(refusal)
            record = {**item, "state": state, "at": _stamp(today),
                      "reason": credentials.redact(reason) if reason else None}
            if note:
                record["note"] = credentials.redact(note)
            if state == "accepted":
                record["change_id"] = None
            if change_id:
                record["change_id"] = change_id
            records.append(record)
        for record in records:
            ledgers.append(path, record, LEDGER)
    return records


def reopen(resolved, item_id: str, *, today: str, reason: str) -> dict | None:
    """Back to accepted, without a new yes: only for an item the owner accepted before.

    For a fix that failed or a finding that came back. None when the item is not
    in a state to reopen or was never accepted.
    """
    path = _ledger(resolved.contract)
    with ledgers.locked(path.parent):
        history = [e for e in ledgers.read_all(path) if e.get("id") == item_id]
        if not history or history[-1]["state"] not in ("shipped", "failed", "verified",
                                                       "in_progress") \
                or not any(e["state"] == "accepted" for e in history):
            return None
        record = {**history[-1], "state": "accepted", "at": _stamp(today), "change_id": None,
                  "reason": credentials.redact(reason)}
        ledgers.append(path, record, LEDGER)
    return record


def accept(resolved, ids: list[str] | None, *, today: str, owner_said: str) -> list[dict]:
    """proposed (or failed, for a retry) -> accepted, with the owner's words.

    ``ids`` None means every proposed item not advised to be left for later or dropped.
    """
    words = credentials.redact(owner_said.strip())
    if approvals.unattended_run(resolved, today):
        raise ActionPlanError("--owner-said is never accepted in an unattended run")
    if len(words) < 2:
        raise ActionPlanError("--owner-said needs the owner's own words")
    current = items(resolved.contract)
    if ids is None:
        ids = [i["id"] for i in sorted(current.values(), key=sort_key)
               if i["state"] == "proposed" and i.get("advice") not in ("later", "drop")]
    wrong = [f"{i} is {current[i]['state']}" for i in ids
             if i in current and current[i]["state"] not in ("proposed", "failed")]
    if wrong:
        raise ActionPlanError(f"only proposed or failed items can be accepted: {', '.join(wrong)}")
    if not ids:
        return []
    return set_state(resolved, ids, "accepted", today=today, note=f'owner said: "{words}"')


def is_owner_action(kind: str, text: str = "") -> bool:
    """Every edge and decision item; console work that is on the floor."""
    return kind in _OWNER_KINDS or (kind == "console" and bool(_CONSOLE_FLOOR.search(text)))


def shorten(text: str, limit: int) -> str:
    """One line of at most ``limit`` characters, cut between words."""
    text = " ".join(str(text or "").split())
    if len(text) <= limit:
        return text
    cut = text[:limit - 3].rsplit(" ", 1)[0].rstrip(" ,;:.(")
    return (cut or text[:limit - 3]) + "..."


def recommend(resolved, item_id: str, advice: str, because: str, *, today: str) -> dict:
    """Keep the engine's advice on a proposed item; the owner still decides."""
    item = items(resolved.contract).get(item_id)
    if item is None:
        raise ActionPlanError(f"no action item: {item_id}", 2)
    if item["state"] != "proposed":
        raise ActionPlanError(f"{item_id} is {item['state']}: advice is for proposed items")
    if advice != "do" and not because.strip():
        raise ActionPlanError(f"--because is required with --recommend {advice}", 2)
    return edit(resolved, item_id, today=today,
                fields={"advice": advice, "advice_reason": because.strip()})


def _new_record(item_id: str, today: str, *, kind: str, title: str, **fields) -> dict:
    record = {"id": item_id, "at": _stamp(today), "kind": kind, "title": title, "family": None,
              "findings": [], "catalog_ids": [], "key": None, "evidence": "", "effect": "",
              "verify": "", "order": None, "batch": None, "state": "proposed",
              "owner_action": False, "note": "", "source_run": None, "change_id": None,
              "reason": None}
    record.update({k: v for k, v in fields.items() if v is not None})
    record["owner_action"] = bool(record["owner_action"]) or is_owner_action(
        kind, f"{title} {record['evidence']}")
    return record


def _next_number(current: dict) -> int:
    return max((number(i) for i in current), default=0) + 1


def add(resolved, *, today: str, kind: str, title: str, **fields) -> dict:
    """Append one proposed item written by hand."""
    if kind not in KINDS:
        raise ActionPlanError(f"unknown kind {kind!r}; expected one of: {', '.join(KINDS)}", 2)
    if not title.strip():
        raise ActionPlanError("an item needs a title", 2)
    contract = resolved.contract
    path = _ledger(contract)
    fields = {k: credentials.redact(v) if isinstance(v, str) else v for k, v in fields.items()}
    with ledgers.locked(path.parent):
        item_id = f"AP-{_next_number(ledgers.current(path))}"
        record = _new_record(item_id, today, kind=kind, title=credentials.redact(title), **fields)
        ledgers.append(path, record, LEDGER)
    return record


def set_owner_action(resolved, item_id: str, owner: bool, *, today: str) -> dict:
    """Mark or unmark an item as the owner's, before any work on it started.

    Edge and decision items are always the owner's.
    """
    item = items(resolved.contract).get(item_id)
    if item is None:
        raise ActionPlanError(f"no action item: {item_id}", 2)
    if not owner and item["kind"] in _OWNER_KINDS:
        raise ActionPlanError(f"{item_id}: every {item['kind']} item is an owner action; the "
                              "engine never ships it")
    if item["state"] in ("in_progress", "shipped", "verified", "dropped"):
        raise ActionPlanError(f"{item_id} is {item['state']}: who acts cannot change any more")
    return edit(resolved, item_id, today=today, fields={"owner_action": owner})


def edit(resolved, item_id: str, *, today: str, fields: dict) -> dict:
    """Append the item with changed descriptive fields; the state stays."""
    path = _ledger(resolved.contract)
    with ledgers.locked(path.parent):
        current = ledgers.current(path)
        if item_id not in current:
            raise ActionPlanError(f"no action item: {item_id}", 2)
        record = {**current[item_id], "at": _stamp(today)}
        record.update({k: credentials.redact(v) if isinstance(v, str) else v
                       for k, v in fields.items() if v is not None})
        ledgers.append(path, record, LEDGER)
    return record


# -- propose -----------------------------------------------------------------

def register_run(contract, run_date: str | None = None) -> tuple[str, dict]:
    """(run date, findings register) of that run, else of the latest that has one."""
    if run_date is None:
        base = runstore.runs_dir(contract)
        dates = sorted((p.name for p in base.iterdir() if (p / REGISTER).is_file()),
                       reverse=True) if base.is_dir() else []
        if not dates:
            raise ActionPlanError("no run has a findings register; run a baseline and "
                                  "`baseline collect` first", 3)
        run_date = dates[0]
    register = runstore.load_json(contract, run_date, REGISTER)
    if not isinstance(register, dict) or not isinstance(register.get("findings"), list):
        raise ActionPlanError(f"run {run_date} has no findings register ({REGISTER})", 3)
    return run_date, register


def _covers(item: dict, finding: dict, key: str) -> bool:
    if item["state"] == "dropped":
        return False
    if finding["id"] in item.get("findings", []):
        return True
    return (item["kind"] == finding.get("kind") and item.get("family") == finding.get("family")
            and (item.get("key") == key or key in item.get("catalog_ids", [])))


def _proposable(register: dict) -> list[dict]:
    """The findings of a register that ``propose`` makes items from."""
    return [f for f in register["findings"]
            if f.get("level") in ("fail", "warn")
            and f.get("state") not in ("not_read", "unavailable")]


def unanswered(contract, run_date: str) -> list[dict]:
    """The findings of that run that no item, dropped ones included, answers yet."""
    _, register = register_run(contract, run_date)
    current = list(items(contract).values())
    return [f for f in _proposable(register)
            if not any(f["id"] in i.get("findings", []) or _covers(i, f, baseline.problem(f))
                       for i in current)]


def _verify_text(finding: dict, audited: set[str]) -> str:
    """What proves the item: an audit check, the catalog's steps, or a second look."""
    if finding.get("source") == baseline.CONTRACT_FILE:
        return "doctor no longer reports it"
    if finding.get("step") == "harness":
        return "migrate harness no longer reports it"
    if finding.get("source") == "checks/market.json":
        return f"market check no longer reports {finding.get('catalog_id')}"
    family = f" --family {finding['family']}" if finding.get("family") else ""
    for seen_by in finding.get("sources") or [finding]:
        check = finding.get("catalog_id") or seen_by.get("check") \
            or str(seen_by.get("id", "")).split(":")[0]
        if seen_by.get("step", finding.get("step")) != "codebase" and check in audited:
            return f"audit run --checks {check}{family} reports no fail or warn"
    seen = f"read again where it was seen: {finding.get('evidence', '')}"
    catalog_id = finding.get("catalog_id")
    return f"{seen} (catalog {catalog_id}, Check)" if catalog_id else seen


def propose(resolved, *, today: str, run_date: str | None = None,
            register: dict | None = None) -> dict:
    """Proposed items from a register: one per (catalog id or message, family, kind)."""
    contract = resolved.contract
    if register is None:
        run_date, register = register_run(contract, run_date)
    entries = {e.id: e for e in catalog.load()[0]}
    audited = {*checks.registry(), *(c.name for c in checks.discover())}
    found = _proposable(register)
    bad = sorted({str(f.get("kind")) for f in found if f.get("kind") not in KINDS})
    if bad:
        raise ActionPlanError(f"the register holds unknown kinds: {', '.join(bad)}", 2)
    found.sort(key=lambda f: (f["level"] != "fail", KINDS.index(f["kind"]),
                              str(f.get("catalog_id") or f.get("check") or ""),
                              baseline.problem(f), str(f.get("family") or ""), f["id"]))
    path = _ledger(contract)
    with ledgers.locked(path.parent):
        current = ledgers.current(path)
        added: dict[str, dict] = {}
        updated: dict[str, dict] = {}
        verified_again: list[str] = []
        next_id = _next_number(current)
        next_order = max((i.get("order") or 0 for i in current.values()), default=0) + 1
        for finding in found:
            key = baseline.problem(finding)
            item = next((i for i in {**current, **updated, **added}.values()
                         if _covers(i, finding, key)), None)
            # The very finding of a dropped item was answered: it is not asked again.
            if item is None and any(finding["id"] in i.get("findings", [])
                                    for i in current.values()):
                continue
            if item is not None:
                if item["state"] == "verified":
                    verified_again.append(item["id"])
                if finding["id"] not in item.get("findings", []):
                    grown = {**item, "findings": [*item.get("findings", []), finding["id"]],
                             "at": _stamp(today)}
                    (added if item["id"] in added else updated)[item["id"]] = grown
                continue
            # One item per role or port: its message says which, the entry's title does not.
            entry = None if finding.get("source") == baseline.CONTRACT_FILE \
                else entries.get(finding.get("catalog_id"))
            title = entry.title if entry else str(finding.get("message") or key)
            item_id = f"AP-{next_id}"
            added[item_id] = _new_record(
                item_id, today, kind=finding["kind"], title=shorten(title, 160),
                family=finding.get("family"), findings=[finding["id"]], key=key,
                catalog_ids=[finding["catalog_id"]] if finding.get("catalog_id") else [],
                evidence=credentials.redact(str(finding.get("evidence", ""))),
                verify=credentials.redact(_verify_text(finding, audited)),
                order=next_order, source_run=run_date,
                owner_action=finding.get("owner_action"))
            next_id += 1
            next_order += 1
        for record in added.values():
            if not record["catalog_ids"] and len(record["findings"]) > 1:
                record["title"] += f" (+{len(record['findings']) - 1} more)"
        for record in [*updated.values(), *added.values()]:
            ledgers.append(path, record, LEDGER)
    return {"run_date": run_date, "added": list(added.values()), "updated": sorted(updated),
            "verified_again": sorted(set(verified_again))}


# -- render ------------------------------------------------------------------

def _clean(value) -> str:
    text = " ".join(str(value if value is not None else "").split())
    return text.replace("<!--", "&lt;!--").replace("|", "\\|")


def render_block(contract) -> str:
    """The generated block, markers included. The same ledger gives the same text."""
    current = sorted(items(contract).values(), key=sort_key)
    state = progress(contract)
    counts = ", ".join(f"{n} {name}" for name, n in state["by_state"].items() if n)
    lines = [START, "",
             f"Phase: {state['phase']}. Verified {state['verified']} of {state['accepted']} "
             f"accepted items." + (f" All items: {counts}." if counts else " No items yet.")]
    for kind in KINDS:
        rows = [i for i in current if i["kind"] == kind and i["state"] != "dropped"]
        if not rows:
            continue
        lines += ["", f"### {kind}", "",
                  "| Order | Id | Title | Family | State | Evidence | Verify |",
                  "|---|---|---|---|---|---|---|"]
        lines += ["| " + " | ".join(_clean(v) or "-" for v in (
            i.get("order"), i["id"], i["title"], i.get("family"), i["state"], i.get("evidence"),
            i.get("verify"))) + " |" for i in rows]
    waiting = waiting_for_owner(current)
    lines += ["", "### Waiting for the owner", ""]
    lines += [f"- {i['id']} ({i['kind']}): {_clean(i['title'])}" for i in waiting] or ["- Nothing."]
    dropped = [i for i in current if i["state"] == "dropped"]
    lines += ["", "### Dropped", ""]
    lines += [f"- {i['id']}: {_clean(i['title'])}. Reason: {_clean(i.get('reason'))}"
              for i in dropped] or ["- Nothing."]
    return "\n".join(lines + ["", END])


def _marker_span(lines: list[str], start: str, end: str) -> tuple[int, int] | None:
    starts = [n for n, line in enumerate(lines) if line.strip() == start]
    ends = [n for n, line in enumerate(lines) if line.strip() == end]
    if not starts and not ends:
        return None
    if len(starts) != 1 or len(ends) != 1 or ends[0] < starts[0]:
        raise ActionPlanError(f"the markers {start} and {end} must appear once each, in that "
                              "order; fix the file by hand", 2)
    return starts[0], ends[0]


def place_block(text: str, block: str, start: str = START, end: str = END) -> str:
    """``text`` with the block between the markers replaced, or appended.

    ``block`` includes its two marker lines. Nothing outside them is changed.
    """
    newline = "\r\n" if "\r\n" in text else "\n"
    block = block.replace("\n", newline)
    lines = text.splitlines(keepends=True)
    span = _marker_span(lines, start, end)
    if span is None:
        if not text:
            return block + newline
        gap = newline if text.endswith("\n") else newline * 2
        return text + gap + block + newline
    first, last = span
    tail = lines[last][len(lines[last].rstrip("\r\n")):]
    return "".join(lines[:first]) + block + tail + "".join(lines[last + 1:])


def _plan_file(contract) -> Path:
    path = contract.role_path("action_plan")
    if path is None:
        raise ActionPlanError("paths.action_plan is not mapped in the contract", 3)
    return path


def rendered(contract) -> tuple[Path, str, str]:
    """(plan file, its text now, the text render would write)."""
    path = _plan_file(contract)
    try:
        now = path.read_bytes().decode("utf-8") if path.is_file() else ""
    except (OSError, UnicodeDecodeError) as exc:
        raise ActionPlanError(f"{path}: cannot read: {exc}", 2) from None
    base = now or TEMPLATE.read_text(encoding="utf-8").replace("{{SITE_NAME}}", contract.name)
    return path, now, place_block(base, render_block(contract))


def render(contract) -> tuple[Path, bool]:
    """Write the generated block; (file, whether it changed)."""
    path, now, wanted = rendered(contract)
    if now == wanted:
        return path, False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(wanted.encode("utf-8"))
    return path, True
