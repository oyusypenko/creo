"""Changes with a written prediction, the gate before a change, and verdicts.

Every rule of the weekly loop that can be checked is checked here: a change
states its number and grading date before it ships; a family is held; a due
verdict comes first; an open alarm blocks unrelated changes; a change needs
this run's ``weekly gate``; a fix that failed twice, and a recovery that two
ranking updates did not reward, go back to the owner; a verdict is never given
early and never claims more than its evidence level allows. A change that is
not live holds its family and is not graded (except evidence check); a
withdrawn change has no verdict and counts only towards the day's limit.

A change has one of two classes. An ``experiment`` (the default) is all of the
above. A ``fix`` corrects something broken: it is linked to accepted action
items, has no prediction and no hold, is judged verified or failed by its
check, and keeps experiments off its family while it is unverified and for
``fix_settle_days`` after it is live. The item states follow the change.
"""

from __future__ import annotations

import re
import statistics
from datetime import date, timedelta

from . import actionplan, ledgers, readonly, runstore

DIRECTIONS = ("up", "down", "hold")
EVIDENCE = ("controlled", "before-after", "check")
VERDICTS = ("worked", "no effect", "worse", "inconclusive")
CLASSES = ("experiment", "fix")
FIX_VERDICTS = ("verified", "failed")
IN_WORK = ("in_progress", "shipped")
MIN_SWING_VALUES = 6
MIN_DAYS = 7
FAILED = ("no effect", "worse")
RECOVERY_UPDATES = 2
GATE_FILE = "checks/gate.json"
RUN_GATE_FIRST = "run weekly gate first"
WITHDRAWN = "withdrawn"
NOT_LIVE = "not live yet: record the live date with changes update"


class GateRefused(Exception):
    """A change or a verdict is refused; ``reasons`` says why. Nothing was written."""

    code = 1

    def __init__(self, reasons: list[str]):
        self.reasons = list(reasons)
        super().__init__("; ".join(self.reasons))


class ChangeError(ValueError):
    """The request itself is incomplete or wrong (usage error, exit 2)."""

    code = 2


def _day(text: str, name: str) -> date:
    try:
        return date.fromisoformat(text)
    except (TypeError, ValueError):
        raise ChangeError(f"{name}: expected a date YYYY-MM-DD, got {text!r}") from None


def _ledger(resolved):
    return ledgers.path(resolved.contract, "changes")


def changes(resolved) -> list[dict]:
    """The current line of every change, in the order the changes were opened."""
    return list(ledgers.current(_ledger(resolved)).values())


def class_of(change: dict) -> str:
    """A line without a class was written by 2.0: an experiment."""
    return change.get("class") or "experiment"


def is_fix(change: dict) -> bool:
    return class_of(change) == "fix"


def experiments(records: list[dict]) -> list[dict]:
    return [c for c in records if not is_fix(c)]


def fix_families(change: dict) -> list[str]:
    """The given family and every family a linked item names."""
    found = change.get("families")
    return found if found is not None else [change.get("family")]


def is_withdrawn(change: dict) -> bool:
    return change.get("state") == WITHDRAWN


def _is_open(change: dict) -> bool:
    return change.get("verdict") is None and not is_withdrawn(change)


def is_live(change: dict, today: str) -> bool:
    """A live date is recorded and has come."""
    live = change.get("live")
    return bool(live) and str(live) <= today


def state_of(change: dict) -> str:
    """Where a change stands: proposed, in review, live, judged or withdrawn."""
    if is_withdrawn(change):
        return WITHDRAWN
    if change.get("verdict") is not None:
        return "judged"
    if change.get("live"):
        return "live"
    return "in review" if change.get("pr") else "proposed"


def due(resolved, today: str) -> list[dict]:
    """Changes whose grading date has come and that have no verdict."""
    _day(today, "today")
    return [c for c in changes(resolved) if _is_open(c) and str(c.get("grade_on", "")) <= today]


def failed_twice(records: list[dict], family: str) -> dict[str, dict]:
    """Metrics of a family whose two most recent judged changes both failed.

    Maps metric to the later of the two. An owner decision for the family,
    recorded on that change on or after its verdict date, lifts the stop.
    """
    by_metric: dict[str, list[dict]] = {}
    judged = [c for c in experiments(records)
              if c.get("family") == family and c.get("verdict") is not None]
    for change in sorted(judged, key=lambda c: str(c.get("verdict_date") or "")):
        by_metric.setdefault(change.get("metric"), []).append(change)
    stopped = {}
    for metric, found in by_metric.items():
        if len(found) < 2 or any(c["verdict"] not in FAILED for c in found[-2:]):
            continue
        decision = found[-1].get("owner_decision") or {}
        if decision.get("family") == family and \
                str(decision.get("date", "")) >= str(found[-1].get("verdict_date") or ""):
            continue
        stopped[metric] = found[-1]
    return stopped


def recovery_stop(resolved, records: list[dict], updates: list[dict] | None, today: str) -> dict:
    """In stage recovery: two ranking updates ended and nothing turned to "worked".

    Updates are counted after the latest of: the first change, the last
    "worked" verdict and the last owner decision. ``state`` is
    "not_applicable", "not_evaluated", "clear" or "stopped".
    """
    if resolved.contract.stage != "recovery":
        return {"state": "not_applicable", "detail": "the site is not in stage recovery"}
    if updates is None:
        return {"state": "not_evaluated",
                "detail": "recovery stop not evaluated: pass --updates-file with the output "
                          "of data updates --json"}
    records = experiments(records)
    made = [c for c in records if not is_withdrawn(c)]
    if not made:
        return {"state": "clear", "detail": "no change has been made yet"}
    marks = [min(str(c.get("opened", "")) for c in made)]
    marks += [str(c.get("verdict_date") or "") for c in records if c.get("verdict") == "worked"]
    marks += [str((c.get("owner_decision") or {}).get("date", "")) for c in records]
    since = max(marks)
    ended = sorted(str(u["end"]) for u in updates
                   if u.get("kind", "ranking") == "ranking" and u.get("end")
                   and since < str(u["end"]) <= today)
    if len(ended) < RECOVERY_UPDATES:
        return {"state": "clear", "detail": f"{len(ended)} ranking update(s) ended since {since}"}
    return {"state": "stopped",
            "detail": f"{len(ended)} ranking updates ended since {since} and no verdict turned to "
                      "\"worked\"; the decision returns to the owner (changes decide)"}


def saved_gate(resolved, today: str) -> dict | None:
    """What ``weekly gate`` wrote for the run dated ``today``, if anything."""
    if resolved.contract.role_path("runs_dir") is None:
        return None
    found = runstore.load_json(resolved.contract, today, GATE_FILE)
    return found if found and found.get("run_date") == today else None


def weekly_gate_reasons(resolved, today: str, family: str | None = None,
                        metric: str | None = None, change_class: str = "experiment",
                        families: list[str] | None = None) -> list[str]:
    """Why this run's ``weekly gate`` does not allow the change; empty when it does.

    ``families`` names every family a fix batch touches, besides ``family``.
    """
    saved = saved_gate(resolved, today)
    if saved is not None and change_class == "fix":
        saved = saved.get("fix")
    if saved is None:
        return [RUN_GATE_FIRST]
    reasons = []
    if not saved.get("phase_allowed"):
        reasons.append("weekly gate stopped the change phase: "
                       + "; ".join(saved.get("phase_reasons") or ["no reason recorded"]))
    for name in families or ([family] if family else []):
        held = (saved.get("families") or {}).get(name)
        if held and not held.get("change_allowed"):
            reasons.append(f"weekly gate holds family {name}: " + "; ".join(held.get("reasons", [])))
    if metric and metric in (saved.get("unread") or []):
        reasons.append(f"the baseline {metric} could not be read this run")
    return reasons


def fix_blocks(resolved, records: list[dict], today: str) -> dict[str, list[str]]:
    """Families no experiment may open on because of fixes, with the reasons.

    A fix that went live less than ``fix_settle_days`` ago, or action items of
    the family in progress or shipped, would spoil the experiment's verdict.
    """
    now = _day(today, "today")
    settle = timedelta(days=resolved.effective["policy"]["fix_settle_days"])
    blocked: dict[str, list[str]] = {}
    for change in records:
        if not is_fix(change) or is_withdrawn(change) or not is_live(change, today):
            continue
        until = _day(change["live"], "live") + settle
        if now < until:
            for name in fix_families(change):
                blocked.setdefault(name, []).append(
                    f"fix {change['id']} settles on family {name} until {until}")
    working: dict[str, list[str]] = {}
    for item in actionplan.items(resolved.contract).values():
        if item.get("family") and item["state"] in IN_WORK:
            working.setdefault(item["family"], []).append(item["id"])
    for name, ids in working.items():
        blocked.setdefault(name, []).append(
            f"family {name} has action items in progress or shipped: {', '.join(sorted(ids))}")
    return blocked


def _due_reason(waiting: list[dict], today: str) -> str:
    text = "grade first: " + ", ".join(c["id"] for c in waiting)
    stuck = [c["id"] for c in waiting
             if (is_fix(c) or c.get("evidence") != "check") and not is_live(c, today)]
    if stuck:
        text += f" ({', '.join(stuck)} not live: changes update --live, or changes withdraw)"
    return text


def gate(resolved, *, today: str, family: str | None = None,
         open_alarms: list[str] | None = None, addresses: str | None = None,
         metric: str | None = None, change_class: str = "experiment",
         families: list[str] | None = None, item_count: int = 0) -> dict:
    """May a change be opened today? A refusal makes the run measure_only.

    For a fix, ``families`` are all families the batch touches (default:
    ``family``) and ``item_count`` the number of items in it. The experiment
    limits (changes per run, holds, the failed-twice stop) do not apply to it.
    """
    _day(today, "today")
    if change_class not in CLASSES:
        raise ChangeError(f"class: expected one of: {', '.join(CLASSES)}")
    fix = change_class == "fix"
    records = changes(resolved)
    paused = bool(resolved.contract.schedule.get("paused"))
    limit = resolved.effective["policy"]["fixes_per_batch" if fix else "changes_per_run"]
    waiting = due(resolved, today)
    holds: dict[str, str] = {}
    unshipped: dict[str, str] = {}
    for change in experiments(records):
        if not _is_open(change):
            continue
        until = str(change.get("hold_until") or "")
        if not is_live(change, today):
            unshipped[change["family"]] = change["id"]
        elif until > today:
            holds[change["family"]] = max(until, holds.get(change["family"], ""))
    opened = [c for c in records if c.get("opened") == today and is_fix(c) == fix]
    reasons = []
    not_now = readonly.reason(resolved, today)
    if not_now:
        reasons.append(not_now)
    if paused:
        reasons.append("paused: " + str(resolved.contract.schedule.get("paused_reason") or "no reason"))
    if waiting:
        reasons.append(_due_reason(waiting, today))
    if fix:
        open_experiments = {c["family"]: c["id"] for c in experiments(records) if _is_open(c)}
        for name in families or ([family] if family else []):
            if name in open_experiments:
                reasons.append(f"family {name} has an experiment that is not judged "
                               f"({open_experiments[name]}): a fix would spoil its verdict")
        if opened:
            reasons.append(f"one fix batch per run: {opened[0]['id']} was opened today")
        if item_count > limit:
            reasons.append(f"too many items for one batch: {item_count}, at most {limit}")
    elif family and family in unshipped:
        reasons.append(f"family {family} is held: {unshipped[family]} is not live yet "
                       "(changes update --live, or changes withdraw)")
    elif family and family in holds:
        reasons.append(f"family {family} is on hold until {holds[family]}")
    holds.update({name: f"{cid} is live (not live yet)" for name, cid in unshipped.items()})
    blocked = {} if fix else fix_blocks(resolved, records, today)
    if family:
        reasons += blocked.get(family, [])
    if not fix:
        if len(opened) >= limit:
            reasons.append(f"changes per run reached: {len(opened)} of {limit}")
        elif family and any(c["family"] == family for c in opened):
            reasons.append(f"family {family} already has a change today")
    if open_alarms and addresses not in open_alarms:
        reasons.append("open alarm(s): " + ", ".join(open_alarms)
                       + "; only a change that addresses one is allowed")
    if not fix and family and metric and metric in failed_twice(records, family):
        reasons.append(f"the same fix has failed twice: family {family}, metric {metric}; record "
                       f"the owner's decision with changes decide --family {family} --note TEXT")
    state = "paused" if paused else "measure_only" if reasons else "full"
    return {"change_allowed": not reasons, "reasons": reasons, "run_state": state,
            "class": change_class, "families_on_hold": {} if fix else holds,
            "fix_holds": {name: "; ".join(found) for name, found in blocked.items()},
            "due": waiting, "changes_this_run": len(opened), "limit": limit}


def _family(resolved, name: str):
    """The contract's family, or None for a site that declares no families."""
    if not name or not name.strip():
        raise ChangeError("family: required")
    families = resolved.contract.families
    if not families:
        return None
    for item in families:
        if item.id == name:
            return item
    raise ChangeError(f"family: {name!r} is not one of: {', '.join(f.id for f in families)}")


def hold_until(resolved, family: str, start: str) -> str:
    """start + hold weeks; a family may lengthen the policy value, never shorten it."""
    item = _family(resolved, family)
    weeks = resolved.effective["policy"]["hold_weeks"]
    if item is not None and item.hold_weeks is not None:
        weeks = max(weeks, item.hold_weeks)
    return (_day(start, "live") + timedelta(weeks=weeks)).isoformat()


def _evidence(resolved, evidence, control, control_baseline, baseline) -> str:
    has_control = control not in (None, "none", "", [])
    if evidence is None:
        if has_control:
            evidence = "controlled"
        else:
            evidence = "check" if resolved.contract.stage == "prelaunch" else "before-after"
    if evidence not in EVIDENCE:
        raise ChangeError(f"evidence: expected one of: {', '.join(EVIDENCE)}")
    if evidence == "controlled" and (not has_control or control_baseline is None or baseline is None):
        raise ChangeError("evidence controlled needs a control other than none, a baseline "
                          "and a control baseline")
    if evidence == "before-after" and baseline is None:
        raise ChangeError("evidence before-after needs a baseline")
    return evidence


def _next_id(records: list[dict], today: str) -> str:
    pattern = re.compile(rf"C-{re.escape(today)}-(\d+)$")
    used = [int(m[1]) for c in records if (m := pattern.match(c["id"]))]
    return f"C-{today}-{max(used, default=0) + 1}"


def _read_only_refusal(resolved, today: str) -> None:
    not_now = readonly.reason(resolved, today)
    if not_now:
        raise GateRefused([not_now])


def open_change(resolved, *, family: str, statement: str, metric: str, baseline: float | None,
                direction: str, grade_on: str | None, today: str, low: float | None = None,
                high: float | None = None, control: str = "none",
                control_baseline: float | None = None, evidence: str | None = None,
                pr: str | None = None, live: str | None = None, addresses: str | None = None,
                open_alarms: list[str] | None = None, noted: dict | None = None) -> dict:
    """Pass this run's weekly gate and the live gate, then append the change."""
    _day(today, "today")
    _read_only_refusal(resolved, today)
    for name, text in (("statement", statement), ("metric", metric)):
        if not text or not text.strip():
            raise ChangeError(f"{name}: required")
    if direction not in DIRECTIONS:
        raise ChangeError(f"direction: expected one of: {', '.join(DIRECTIONS)}")
    _family(resolved, family)
    level = _evidence(resolved, evidence, control, control_baseline, baseline)
    until = hold_until(resolved, family, live or today)
    chosen = bool(grade_on)
    grade_on = grade_on or until
    if chosen and live and level != "check":
        floor = _day(live, "live") + timedelta(days=MIN_DAYS)
        if _day(grade_on, "grade_on") < floor:
            raise ChangeError(f"grade_on: {grade_on} is before {floor}, {MIN_DAYS} days after "
                              "the change is live")
    earliest = _day(today, "today") + timedelta(days=0 if level == "check" else MIN_DAYS)
    if _day(grade_on, "grade_on") < earliest:
        raise ChangeError(f"grade_on: {grade_on} is before {earliest}, the earliest date for "
                          f"evidence {level}")
    predicted = {"direction": direction}
    predicted.update({k: v for k, v in (("low", low), ("high", high)) if v is not None})
    path = _ledger(resolved)
    saved = saved_gate(resolved, today) or {}
    alarms = list(dict.fromkeys([*(open_alarms or []), *saved.get("open_alarms", [])]))
    with ledgers.locked(path.parent):
        verdict = gate(resolved, today=today, family=family, open_alarms=alarms,
                       addresses=addresses, metric=metric.strip())
        refused = verdict["reasons"] + weekly_gate_reasons(
            resolved, today, family, None if level == "check" else metric.strip())
        if refused:
            raise GateRefused(refused)
        record = {
            "id": _next_id(changes(resolved), today), "opened": today, "family": family,
            "statement": statement.strip(), "metric": metric.strip(), "baseline": baseline,
            "predicted": predicted, "grade_on": grade_on, "control": control or "none",
            "control_baseline": control_baseline, "evidence": level, "pr": pr, "live": live,
            "hold_until": until, "grade_on_chosen": chosen, "verdict": None, "verdict_date": None, "observed": None,
            "control_observed": None, "confounders": [],
        }
        if addresses:
            record["addresses"] = addresses
        record.update(noted or {})
        ledgers.append(path, record, "changes")
    return record


def _fix_items(resolved, family: str | None, ids: list[str]) -> list[dict]:
    """The items of a batch; only accepted items the engine may ship."""
    current = actionplan.items(resolved.contract)
    unknown = [i for i in ids if i not in current]
    if unknown:
        raise ChangeError(f"item: no action item: {', '.join(unknown)}")
    scope = resolved.effective["policy"]["fix_scope"]
    refused = []
    for ident in ids:
        item = current[ident]
        if item.get("owner_action"):
            refused.append(f"{ident} is for the owner: the engine never ships it")
        elif item["state"] == "failed":
            refused.append(f"{ident} failed: the owner accepts it again first "
                           f"(actionplan accept {ident} --owner-said TEXT)")
        elif item["state"] != "accepted":
            refused.append(f"{ident} is {item['state']}, not accepted")
        if scope == "family" and family is None and item.get("family"):
            refused.append(f"{ident} belongs to family {item['family']}; with fix_scope "
                           "\"family\" a batch without --family takes only site-wide items")
        elif scope == "family" and item.get("family") not in (None, family):
            refused.append(f"{ident} belongs to family {item['family']}; with fix_scope "
                           f"\"family\" this batch is for {family}")
    if refused:
        raise GateRefused(refused)
    return [current[i] for i in ids]


def _follow(resolved, change: dict, expected: str, state: str, today: str,
            reason: str | None = None) -> None:
    """Move the change's items that are still in ``expected``; others are left alone."""
    current = actionplan.items(resolved.contract)
    ids = [i for i in change.get("items", [])
           if i in current and current[i]["state"] == expected
           and current[i].get("change_id") == change["id"]]
    if ids:
        actionplan.set_state(resolved, ids, state, today=today, change_id=change["id"],
                             reason=reason)


def open_fix(resolved, *, family: str | None = None, statement: str, check: str, items: list[str], today: str,
             pr: str | None = None, live: str | None = None, addresses: str | None = None,
             open_alarms: list[str] | None = None, noted: dict | None = None) -> dict:
    """Pass both gates, append a fix change and move its items to in_progress.

    Without ``family`` the batch is site-wide: its items have no family (any
    family under fix_scope "site"), and ``families`` lists those they name.
    """
    now = _day(today, "today")
    _read_only_refusal(resolved, today)
    for name, text in (("statement", statement), ("check", check)):
        if not text or not text.strip():
            raise ChangeError(f"{name}: required")
    ids = list(dict.fromkeys(items or []))
    if not ids:
        raise ChangeError("item: a fix needs at least one action item")
    if family is not None:
        _family(resolved, family)
    start = _day(live, "live") if live else now
    settle = timedelta(days=resolved.effective["policy"]["fix_settle_days"])
    path = _ledger(resolved)
    saved = saved_gate(resolved, today) or {}
    alarms = list(dict.fromkeys([*(open_alarms or []), *saved.get("open_alarms", [])]))
    with ledgers.locked(path.parent):
        linked = _fix_items(resolved, family, ids)
        touched = sorted({name for name in (family, *(i.get("family") for i in linked)) if name})
        verdict = gate(resolved, today=today, family=family, families=touched,
                       item_count=len(ids), open_alarms=alarms, addresses=addresses,
                       change_class="fix")
        refused = verdict["reasons"] + weekly_gate_reasons(
            resolved, today, family, change_class="fix", families=touched)
        if refused:
            raise GateRefused(refused)
        record = {
            "id": _next_id(changes(resolved), today), "class": "fix", "opened": today,
            "family": family or "site", "families": touched, "statement": statement.strip(),
            "check": check.strip(), "items": ids, "evidence": "check", "pr": pr, "live": live,
            "grade_on": (start + timedelta(days=MIN_DAYS)).isoformat(),
            "hold_until": (start + settle).isoformat(), "verdict": None, "verdict_date": None,
        }
        if addresses:
            record["addresses"] = addresses
        record.update(noted or {})
        ledgers.append(path, record, "changes")
    # outside the lock: set_state takes the same folder lock itself
    actionplan.set_state(resolved, ids, "in_progress", today=today, change_id=record["id"])
    if live:
        _follow(resolved, record, "in_progress", "shipped", today)
    return record


def _existing(path, change_id: str) -> dict:
    change = ledgers.current(path).get(change_id)
    if change is None:
        raise ChangeError(f"no change with id {change_id}")
    return change


def update_change(resolved, change_id: str, *, today: str, pr: str | None = None,
                  live: str | None = None, note: str | None = None) -> dict:
    """Append the pull request, live date or a note of a change.

    A live date restarts the hold from that day. A default grading date moves
    with the hold; a chosen one is kept, but not earlier than 7 days after the
    live date unless the evidence is check.
    """
    _day(today, "today")
    given = {"pr": pr, "live": live, "note": note}
    given = {key: value.strip() for key, value in given.items() if value is not None}
    if not given or not all(given.values()):
        raise ChangeError("give --pr, --live or --note, each with a value")
    path = _ledger(resolved)
    with ledgers.locked(path.parent):
        change = _existing(path, change_id)
        if is_withdrawn(change):
            raise GateRefused([f"{change_id} was withdrawn"])
        record = {**change, **given}
        if "live" in given and is_fix(change):
            start = _day(given["live"], "live")
            settle = timedelta(days=resolved.effective["policy"]["fix_settle_days"])
            record["hold_until"] = (start + settle).isoformat()
            if _is_open(change):
                record["grade_on"] = (start + timedelta(days=MIN_DAYS)).isoformat()
        elif "live" in given:
            start = _day(given["live"], "live")
            until = hold_until(resolved, change["family"], given["live"])
            chosen = change.get("grade_on_chosen",
                                change.get("grade_on") != change.get("hold_until"))
            record.update(hold_until=until, grade_on_chosen=chosen)
            if _is_open(change):
                grade_on = _day(change.get("grade_on"), "grade_on")
                if not chosen:
                    grade_on += _day(until, "hold_until") - _day(change.get("hold_until"),
                                                                 "hold_until")
                elif change.get("evidence") != "check":
                    grade_on = max(grade_on, start + timedelta(days=MIN_DAYS))
                record["grade_on"] = grade_on.isoformat()
        ledgers.append(path, record, "changes")
    if "live" in given and is_fix(record):
        _follow(resolved, record, "in_progress", "shipped", today)
    return record


def withdraw_change(resolved, change_id: str, *, reason: str, today: str) -> dict:
    """Append the withdrawal of a change that has no verdict."""
    _day(today, "today")
    if not reason or not reason.strip():
        raise ChangeError("reason: required, why the change is withdrawn")
    path = _ledger(resolved)
    with ledgers.locked(path.parent):
        change = _existing(path, change_id)
        if not _is_open(change):
            raise GateRefused([f"{change_id} is already {state_of(change)}"])
        if is_fix(change) and change.get("live"):
            raise GateRefused([f"{change_id} has a live date: judge it with changes grade "
                               "--passed or --failed"])
        record = {**change, "state": WITHDRAWN, "withdrawn_reason": reason.strip(),
                  "withdrawn_date": today}
        ledgers.append(path, record, "changes")
    if is_fix(record):
        _follow(resolved, record, "in_progress", "accepted", today)
    return record


def swing(values: list[float]) -> float | None:
    """Median absolute week-over-week relative change; None with fewer than 6 values."""
    if len(values) < MIN_SWING_VALUES:
        return None
    moves = [abs(b - a) / abs(a) for a, b in zip(values, values[1:]) if a]
    return statistics.median(moves) if moves else None


def _relative(observed, baseline) -> float | None:
    if observed is None or not baseline:
        return None
    return (observed - baseline) / abs(baseline)


def _signed(move: float, direction: str, threshold: float, inside: str) -> str:
    """Name a move against the predicted direction; rounding keeps the edge inside."""
    move, threshold = round(move, 9), round(threshold, 9)
    if direction == "hold":
        return "worse" if move < -threshold else "worked"
    if direction == "down":
        move = -move
    if move > threshold:
        return "worked"
    return "worse" if move < -threshold else inside


def _judge(change: dict, *, observed, control_observed, threshold: float,
           swing_known: bool, passed, confounders) -> str:
    level = change.get("evidence")
    direction = change["predicted"]["direction"]
    if level == "check":
        if passed is None:
            raise ChangeError("evidence check: say whether the check passed or failed")
        return "worked" if passed else "no effect"
    move = _relative(observed, change.get("baseline"))
    if move is None:
        return "inconclusive"
    if level == "controlled":
        control = _relative(control_observed, change.get("control_baseline"))
        if control is None:
            return "inconclusive"
        return _signed(move - control, direction, threshold, "no effect")
    if confounders or (not swing_known and direction != "hold"):
        return "inconclusive"
    return _signed(move, direction, threshold, "inconclusive")


def grade(resolved, change_id: str, *, today: str, observed: float | None = None,
          control_observed: float | None = None, swing_value: float | None = None,
          passed: bool | None = None, confounders: list[str] | None = None,
          update_ended: str | None = None, note: str | None = None) -> dict:
    """Append the verdict line for one change."""
    now = _day(today, "today")
    if swing_value is not None and swing_value < 0:
        raise ChangeError("swing: expected a number of at least 0")
    path = _ledger(resolved)
    with ledgers.locked(path.parent):
        change = _existing(path, change_id)
        if is_withdrawn(change):
            raise GateRefused([f"{change_id} was withdrawn"])
        if is_fix(change):
            if observed is not None or control_observed is not None or swing_value is not None:
                raise ChangeError("a fix is judged by its check only: --passed or --failed")
            record = _fix_verdict(change, today, passed, confounders, note)
            ledgers.append(path, record, "changes")
        else:
            record = None
    if record is not None:
        state = record["verdict"]
        reason = None
        if state == "failed":
            reason = record.get("note") or f"the check failed: {record.get('check')}"
        _follow(resolved, record, "shipped", state, today, reason)
        return record
    with ledgers.locked(path.parent):
        change = _existing(path, change_id)
        early = []
        if change.get("evidence") != "check" and not is_live(change, today):
            early.append(NOT_LIVE)
        if not _is_open(change):
            early.append(f"{change_id} already has the verdict {change['verdict']!r}")
        if now < _day(change.get("grade_on"), "grade_on"):
            early.append(f"too early: {change_id} is graded on {change['grade_on']}")
        if update_ended:
            earliest = _day(update_ended, "update_ended") + timedelta(days=MIN_DAYS)
            if now < earliest:
                early.append(f"too early: wait until {earliest}, {MIN_DAYS} days after the update")
        if early:
            raise GateRefused(early)
        threshold = swing_value
        if threshold is None:
            threshold = resolved.effective["policy"]["verdict_min_effect"]
        verdict = _judge(change, observed=observed, control_observed=control_observed,
                         threshold=threshold, swing_known=swing_value is not None,
                         passed=passed, confounders=confounders)
        record = {**change, "verdict": verdict, "verdict_date": today, "observed": observed,
                  "control_observed": control_observed, "confounders": list(confounders or [])}
        if change.get("evidence") != "check":
            record["threshold"] = threshold
            record["threshold_source"] = "verdict_min_effect" if swing_value is None else "swing"
        else:
            record["passed"] = passed
        if note and note.strip():
            record["note"] = note.strip()
        ledgers.append(path, record, "changes")
    return record


def _fix_verdict(change: dict, today: str, passed: bool | None,
                 confounders: list[str] | None, note: str | None) -> dict:
    """verified or failed, from the day the fix is live; there is no hold to wait for."""
    early = []
    if not is_live(change, today):
        early.append(NOT_LIVE)
    if not _is_open(change):
        early.append(f"{change['id']} already has the verdict {change['verdict']!r}")
    if early:
        raise GateRefused(early)
    if passed is None:
        raise ChangeError("a fix: say whether its check passed or failed")
    if passed and not (note or "").strip():
        raise ChangeError("say what was checked")
    record = {**change, "verdict": "verified" if passed else "failed", "verdict_date": today,
              "passed": passed, "confounders": list(confounders or [])}
    if note and note.strip():
        record["note"] = note.strip()
    return record


def decide(resolved, *, family: str, note: str, today: str) -> list[dict]:
    """Record the owner's decision on a family; lifts the two owner stops.

    A decision is a new ledger line of a change with ``owner_decision`` added.
    """
    _day(today, "today")
    _family(resolved, family)
    if not note or not note.strip():
        raise ChangeError("note: required, what the owner decided")
    path = _ledger(resolved)
    with ledgers.locked(path.parent):
        records = experiments(changes(resolved))
        targets = list(failed_twice(records, family).values())
        if not targets and resolved.contract.stage == "recovery" and records:
            made = [c for c in records if not is_withdrawn(c)]
            targets = ([c for c in made if c.get("family") == family] or made)[-1:]
        if not targets:
            raise GateRefused([f"there is no stop to lift for family {family}"])
        decision = {"family": family, "date": today, "note": note.strip()}
        written = [{**target, "owner_decision": decision} for target in targets]
        for record in written:
            ledgers.append(path, record, "changes")
    return written


def summary(resolved) -> dict:
    """Judged experiments by evidence level and verdict; fixes counted apart."""
    records = changes(resolved)
    levels: dict[str, dict[str, int]] = {}
    judged = [c for c in experiments(records) if c.get("verdict") is not None]
    for change in judged:
        counts = levels.setdefault(change.get("evidence") or "unknown", {})
        counts[change["verdict"]] = counts.get(change["verdict"], 0) + 1
    result = {"judged": len(judged), "by_evidence": levels}
    fixes = [c for c in records if is_fix(c)]
    if fixes:
        result["fixes"] = {name: sum(c.get("verdict") == name for c in fixes)
                           for name in FIX_VERDICTS}
    return result
