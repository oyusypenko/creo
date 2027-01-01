"""The path of a project: seven stages from connecting it to the daily routine.

Rules held here: the state of a stage comes from what the project's files say,
read through the helpers that judge them elsewhere; a file that merely exists
proves nothing, and what cannot be read is said to be not read and is never
done. Nothing here writes, except ``mark_strategy``, which puts two comment
markers around the strategy the owner confirmed. The same files and date give
the same answer.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from . import (actionplan, approvals, baseline, cron, daily, doctor, market, ops, ports, readonly,
               rolestate, runstore, setup_gaps)
from .resolver import Resolved

STAGES = (
    ("connect", "Connect the project", "/creo-seo:setup"),
    ("prepare", "Fill in what setup left empty", "by hand, checked with /creo-seo:doctor"),
    ("baseline", "Audit everything once", "/creo-seo:baseline"),
    ("action_plan", "Confirm the action plan", "the owner, in /creo-seo:baseline"),
    ("fixes", "Ship the fixes", "/creo-seo:weekly"),
    ("strategy", "Write the operating plan", "/creo-seo:strategy"),
    ("routine", "Switch on the daily job", "/creo-seo:setup (schedule), then /creo-seo:daily"),
)
TITLES = {ident: title for ident, title, _ in STAGES}
PLANS = (
    ("adoption", "Adoption plan", "How do we move to the engine?", ("connect", "prepare")),
    ("action", "Action plan", "What is broken, and how do we fix it?",
     ("baseline", "action_plan", "fixes")),
    ("operating", "Operating plan", "How do we grow from here?", ("strategy", "routine")),
)
PLAN_OF = {stage: plan for plan, _, _, stages in PLANS for stage in stages}
SETUP = "/creo-seo:setup"
STRATEGY_START = "<!-- creo:strategy:start -->"
STRATEGY_END = "<!-- creo:strategy:end -->"
_HEADING = re.compile(r"^## +Strategy\b")


@dataclass
class _Answer:
    done: bool
    detail: str
    next: str = ""
    blocked_by: str | None = None


def _relative(contract, path: Path) -> str:
    return path.relative_to(contract.root).as_posix() \
        if path.is_relative_to(contract.root) else path.name


def _where(contract, role: str) -> str:
    path = contract.role_path(role)
    return _relative(contract, path) if path else f"paths.{role} (not mapped)"


def _toml(contract) -> str:
    return _relative(contract, contract.path)


def _paused(contract) -> bool:
    return bool(contract.schedule.get("paused"))


# -- the seven stages ---------------------------------------------------------

def _connect(resolved: Resolved, today: str, checks) -> _Answer:
    if checks is None:
        checks = doctor.run(resolved, extra={"today": today})
    failed = [c.id for c in checks if c.status == "fail" and not c.id.startswith("probe.")]
    if failed:
        return _Answer(False, f"doctor: {len(failed)} failed check(s): {', '.join(failed)}",
                       "Fix the failed checks that /creo-seo:doctor names")
    return _Answer(True, "doctor: no failed check, conformance "
                   f"{doctor.conformance(resolved)['level']}")


def _prepare(resolved: Resolved, today: str, checks) -> _Answer:
    contract = resolved.contract
    missing, write, declare = [], [], []
    for role in ("local_rules", "facts"):
        found = rolestate.state(contract, role)
        if found != "written":
            word = {"template": "still the template", "missing": "no file",
                    "unknown": "not read"}[found]
            missing.append(f"{role}: {word}")
            write.append(_where(contract, role))
    for port in ports.missing(contract):
        if port.level == 1:
            missing.append(f"adapters.{port.name} not declared")
            declare.append(f"adapters.{port.name}")
    for name, key in setup_gaps.undecided_modules(contract):
        missing.append(f"{name}: undecided")
        declare.append(key)
    if market.undecided(contract):
        missing.append("market data: undecided")
        declare.append('[market] service = "none" or [sources.market_*]')
    if not missing:
        return _Answer(True, "local rules and facts written, C1 ports declared, no module "
                       "left undecided")
    steps = [f"write {' and '.join(write)}"] if write else []
    if declare:
        none = ' (a source you do without: access = "none")' \
            if any(k.startswith("sources.") for k in declare) else ""
        steps.append(f"declare {', '.join(dict.fromkeys(declare))} in {_toml(contract)}{none}")
    text = ", ".join(steps)
    return _Answer(False, "; ".join(missing),
                   f"{text[0].upper()}{text[1:]}, then run /creo-seo:doctor")


def _baseline(resolved: Resolved, today: str, checks) -> _Answer:
    contract = resolved.contract
    last = ops.last_baseline(contract, today)
    if last:
        return _Answer(True, f"finished baseline of {last}")
    try:
        started = baseline.latest_open(contract, today)
    except runstore.RunStoreError:
        started = None
    if started:
        steps = baseline.load_state(contract, started)["steps"]
        pending = sum(entry["status"] == "pending" for entry in steps.values())
        return _Answer(False, f"baseline of {started} is open, {pending} step(s) pending",
                       f"Finish the baseline of {started} with /creo-seo:baseline")
    return _Answer(False, "no finished baseline", "Run /creo-seo:baseline")


def _action_plan(resolved: Resolved, today: str, checks) -> _Answer:
    contract = resolved.contract
    state = actionplan.progress(contract)
    proposed, total = state["by_state"]["proposed"], state["total"]
    last = ops.last_baseline(contract, today)
    if proposed:
        return _Answer(False, f"{total} item(s), {proposed} still proposed",
                       f"Accept or drop the {proposed} proposed item(s) in "
                       f"{_where(contract, 'action_plan')} with /creo-seo:baseline; "
                       "only the owner's words accept them")
    if not last:
        return _Answer(False, f"{total} item(s), no finished baseline" if total
                       else "no action items", "Run /creo-seo:baseline to propose the action plan")
    missing = len(actionplan.unanswered(contract, last))
    if missing:
        return _Answer(False, f"{missing} finding(s) of the baseline of {last} not proposed yet",
                       "Run `actionplan propose` inside /creo-seo:baseline, then accept or drop "
                       "what it proposes")
    if not total:
        return _Answer(True, "the baseline proposed nothing")
    return _Answer(True, f"{total} item(s), {total - state['by_state']['dropped']} accepted, "
                   f"{state['by_state']['dropped']} dropped")


def _fixes(resolved: Resolved, today: str, checks) -> _Answer:
    contract = resolved.contract
    state = actionplan.progress(contract)
    confirmed = _action_plan(resolved, today, checks).done
    detail = f"{state['verified']} of {state['accepted']} accepted item(s) verified"
    if state["waiting_for_owner"]:
        detail += f", {state['waiting_for_owner']} waiting for the owner"
    if confirmed and state["phase"] == "operating":
        return _Answer(True, detail)
    batch = actionplan.next_batch(contract)
    if not confirmed:
        detail, todo = "no confirmed action plan yet", "Confirm the action plan first"
    elif batch["items"]:
        todo = f"Run /creo-seo:weekly: it ships the next batch of {len(batch['items'])} fix(es)"
    elif len(batch["waiting_for_owner"]) == len(actionplan.open_items(contract)):
        todo = (f"Do the {len(batch['waiting_for_owner'])} owner item(s) in "
                f"{_where(contract, 'action_plan')}, then report them in /creo-seo:weekly")
    else:
        todo = "Run /creo-seo:weekly: it verifies the fixes in flight"
    blocked = None
    if _paused(contract):
        blocked = "the contract is paused: fixes ship through the weekly run"
        todo = (f"Lift [schedule] paused in {_toml(contract)} when the owner says so, then run "
                "/creo-seo:weekly")
    return _Answer(False, detail, todo, blocked)


def _written_strategy(text: str) -> bool:
    """Is there something of the project's own between the two markers?"""
    lines = text.splitlines()
    span = actionplan._marker_span(lines, STRATEGY_START, STRATEGY_END)
    return span is not None and _has_content("\n".join(lines[span[0] + 1:span[1]]))


def _has_content(text: str) -> bool:
    template = (rolestate._TEMPLATES / "PLAN.md").read_text(encoding="utf-8")
    known = set(rolestate._content(template)[0])
    return any(line not in known for line in rolestate._content(text)[0])


def _strategy(resolved: Resolved, today: str, checks) -> _Answer:
    contract = resolved.contract
    where = _where(contract, "plan")
    todo = f"Run /creo-seo:strategy: it writes the strategy into {where}"
    path = contract.role_path("plan")
    if path is None or not path.is_file():
        return _Answer(False, f"no plan file: {where}", todo)
    if _written_strategy(path.read_text(encoding="utf-8-sig")):
        return _Answer(True, f"confirmed strategy in {where}")
    return _Answer(False, f"no confirmed strategy in {where}", todo)


def _last_run(contract, today: str) -> str | None:
    """The newest date the daily or the weekly run left, paused lines aside."""
    days = [line["date"] for line in daily.lines(contract) if line.get("state") != "paused"]
    days += [row["run_date"] for row in ops._rows(contract, today)
             if row.get("run_state") != "paused"]
    return max((d for d in days if d <= today), default=None)


def _routine(resolved: Resolved, today: str, checks) -> _Answer:
    contract = resolved.contract
    if _paused(contract):
        reason = f"paused: {contract.schedule.get('paused_reason')}"
        return _Answer(False, reason,
                       f"Lift [schedule] paused in {_toml(contract)} when the owner says so",
                       "the contract is paused: no routine runs")
    schedule = "Set up the one daily job with /creo-seo:setup (schedule)"
    text = contract.schedule.get("cron")
    if not text:
        return _Answer(False, "no schedule is declared", schedule)
    days = cron.parse(text)
    if days is None:
        return _Answer(False, f"schedule.cron {text!r}: not read", schedule)
    cadence = ops.cadence(resolved)
    if cadence["daily"] and not days.every_day:
        return _Answer(False, "the schedule does not fire every day", schedule)
    if not cadence["daily"] and cron.WEEKDAYS.index(cadence["weekly_day"]) not in days.weekdays:
        return _Answer(False, "the schedule does not fire on the weekly day", schedule)
    last = _last_run(contract, today)
    if last is None or (date.fromisoformat(today) - date.fromisoformat(last)).days \
            >= ops.LATE_AFTER_DAYS:
        found = f"the newest is of {last}" if last else "there is none"
        return _Answer(False, f"schedule declared, no daily or weekly line of the last "
                       f"{ops.LATE_AFTER_DAYS} days ({found})",
                       "Run /creo-seo:daily, and check that the scheduled job starts it")
    return _Answer(True, f"scheduled, last line {last}")


_JUDGE = {"connect": _connect, "prepare": _prepare, "baseline": _baseline,
          "action_plan": _action_plan, "fixes": _fixes, "strategy": _strategy,
          "routine": _routine}


def current_before_fixes(resolved: Resolved, today: str) -> tuple[int, str]:
    """The first unfinished stage of 1 to 4: where a read-only start stands."""
    for number, (ident, title, _) in enumerate(STAGES[:4], 1):
        try:
            done = _JUDGE[ident](resolved, today, None).done
        except Exception:  # not read is not done
            done = False
        if not done:
            break
    return number, title


# -- the path -----------------------------------------------------------------

def _plans(done: set[str], current: str | None) -> list[dict]:
    return [{"id": plan, "title": title, "question": question,
             "state": "done" if done.issuperset(stages)
             else "current" if current in stages else "later"}
            for plan, title, question, stages in PLANS]


def _market_step(contract, today: str) -> list[str]:
    """The first open set-up step of the market data service."""
    try:
        found = market.hints(contract, today) if market.declared(contract) else []
    except runstore.RunStoreError:
        return []
    return [f"market data set-up: {found[0]} (/creo-seo:market)"] if found else []


def _also(current: str, done: set[str], blocked: set[str]) -> list[str]:
    """What can be done beside the current stage; never a blocked one."""
    out = []
    if current == "prepare" and "baseline" not in done | blocked:
        out.append("audit everything once (/creo-seo:baseline)")
    if current != "strategy" and "strategy" not in done | blocked and "baseline" in done:
        out.append("write the operating plan (/creo-seo:strategy)")
    if current not in ("connect", "routine") and "routine" not in done | blocked:
        out.append("switch on the daily job (/creo-seo:setup, then /creo-seo:daily)")
    return out


def _routines_text(resolved: Resolved, today: str) -> str:
    dates = ops.next_dates(resolved, today)
    due = [name for name, day in dates.items() if day == today]
    later = ", ".join(f"{name} {day}" for name, day in dates.items() if day != today)
    text = f"Due now: {', '.join(due)}" if due else "Nothing is due today"
    return f"{text}; next: {later}" if later else text


def compute(resolved: Resolved | None, today: str, checks=None) -> dict:
    """``resolved`` None: no contract here. ``checks``: doctor's, when already run."""
    answers = {}
    for ident, _, _ in STAGES:
        if resolved is None:
            answers[ident] = _Answer(False, "no contract in this folder", SETUP)
            continue
        try:
            answers[ident] = _JUDGE[ident](resolved, today, checks)
        except Exception as exc:  # one unreadable file must not hide the path
            answers[ident] = _Answer(False, f"not read: {type(exc).__name__}",
                                     "Fix what /creo-seo:doctor reports")
    if resolved is not None and _paused(resolved.contract) and not answers["fixes"].done:
        answers["fixes"].blocked_by = "the contract is paused: fixes ship through the weekly run"
    done = {ident for ident, answer in answers.items() if answer.done}
    current = next((ident for ident, _, _ in STAGES if ident not in done), None)
    stages = []
    for number, (ident, title, workflow) in enumerate(STAGES, 1):
        answer = answers[ident]
        state = "done" if answer.done else "current" if ident == current else "later"
        stages.append({"number": number, "id": ident, "plan": PLAN_OF[ident], "title": title,
                       "state": state,
                       "detail": " ".join(answer.detail.split()), "workflow": workflow,
                       "blocked_by": answer.blocked_by,
                       "next": None if answer.done else answer.next})
    operating = current is None
    blocked = {s["id"] for s in stages if s["blocked_by"]}
    read_only = resolved is not None and readonly.on(resolved, today)
    if read_only:  # the job is scheduled outside the repository
        blocked.add("routine")
    if operating:
        sentence = f"{_routines_text(resolved, today)}."
    elif resolved is None:
        sentence = SETUP
    else:
        sentence = f"{answers[current].next}."
    return {"stages": stages, "plans": _plans(done, current), "current": current,
            "next": sentence, "operating": operating, "read_only": read_only,
            "site": resolved.contract.name if resolved else None,
            "also": [] if operating or resolved is None
            else _also(current, done, blocked) + _market_step(resolved.contract, today)}


def document(found: dict) -> dict:
    """The ``--json`` shape."""
    return {key: found[key]
            for key in ("stages", "plans", "current", "next", "operating", "read_only")}


def _current(found: dict) -> dict:
    return next(s for s in found["stages"] if s["id"] == found["current"])


def summary(found: dict) -> str:
    """The one line of ``ops status`` and ``doctor``."""
    if found["operating"]:
        return "Path: operating, 7 of 7 stages done"
    stage = _current(found)
    return f"Path: stage {stage['number']} of {len(STAGES)}, {stage['title']}"


def short(found: dict) -> str:
    """The cell of the portfolio board."""
    if found["operating"]:
        return "7/7 operating"
    return f"{_current(found)['number']}/{len(STAGES)} {found['current']}"


def here(found: dict) -> str:
    if found["operating"]:
        return "You are here: operating"
    stage = _current(found)
    return f"You are here: {stage['number']} {stage['title']}"


def next_line(found: dict) -> str:
    return f"Next: {found['next']}"


def text_lines(found: dict) -> list[str]:
    where = f"Path of {found['site']}" if found["site"] else "Path (no contract here)"
    if found["operating"]:
        title = f"{where}: operating, 7 of 7 stages done"
    else:
        stage = _current(found)
        title = f"{where}: stage {stage['number']} of {len(STAGES)}, {stage['title']}"
    width = max(len(t) for t in TITLES.values())
    lines = [title]
    if found["read_only"]:
        lines.append(readonly.LINE)
    heads = {plan: f"{name}: {question}" for plan, name, question, _ in PLANS}
    for stage in found["stages"]:
        head = heads.pop(stage["plan"], None)
        if head:
            lines.append(head)
        detail = stage["detail"]
        if stage["blocked_by"]:
            detail += f" [blocked: {stage['blocked_by']}]"
        lines.append(f"{stage['number']}  {stage['title']:<{width}}  {stage['state']:<7}  {detail}")
    lines += [here(found), next_line(found)]
    if found["also"]:
        lines.append(f"Also possible now: {'; '.join(found['also'])}")
    return lines


# -- the strategy marker ------------------------------------------------------

def mark_strategy(resolved: Resolved, today: str) -> dict:
    """Put the two markers around the ``## Strategy`` section of the plan file."""
    path = resolved.contract.role_path("plan")
    if path is None:
        raise ops.OpsError("paths.plan is not mapped in the contract", code=3)
    if approvals.unattended_run(resolved, today):
        raise ops.OpsError("an unattended run never marks a strategy as confirmed")
    try:
        text = path.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ops.OpsError(f"cannot read {path}: {type(exc).__name__}") from None
    newline = "\r\n" if "\r\n" in text else "\n"
    lines = text.splitlines()
    if actionplan._marker_span(lines, STRATEGY_START, STRATEGY_END) is not None:
        if not _written_strategy(text):
            raise ops.OpsError("the strategy block holds only the template")
        return {"path": str(path), "changed": False}
    headings = [n for n, line in enumerate(lines) if _HEADING.match(line)]
    if len(headings) != 1:
        raise ops.OpsError(f"{path}: expected one \"## Strategy\" heading, found {len(headings)}")
    first = headings[0]
    end = next((n for n in range(first + 1, len(lines))
                if lines[n].startswith(("# ", "## ")) or lines[n].strip() == ops.START),
               len(lines))
    while not lines[end - 1].strip():
        end -= 1
    if not _has_content("\n".join(lines[first:end])):
        raise ops.OpsError(f"{path}: the Strategy section holds only the template")
    lines[first:end] = [STRATEGY_START, *lines[first:end], STRATEGY_END]
    tail = newline if text.endswith(("\n", "\r")) else ""
    runstore.write_atomic(path, (newline.join(lines) + tail).encode("utf-8"))
    return {"path": str(path), "changed": True}
