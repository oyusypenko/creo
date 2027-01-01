"""The fix run: every accepted fix, shipped end to end in one resumable run.

Rules held here: only an interactive session runs it, never a schedule; it works
while the routines are paused; a fix change opens only inside it; a merge needs
the owner's words for exactly the commit that was verified locally, checks that
are not failing, and a command that forces nothing; a new commit voids the
approval; a release has its own; an item that fails goes back to accepted, and
after two failures it stops; nothing is called fixed without evidence, and what
waits for a search engine is never called fixed.
"""

from __future__ import annotations

import re
import shlex
import subprocess
import time
from datetime import date, datetime, timezone
from pathlib import Path

from . import (actionplan, approvals, baseline, credentials, ledgers, ops, readonly, runstore,
               verdict)

STATE_FILE = "ship-fixes.json"
RECHECK_FILE = "lists/recheck.json"
REPORT = "ship-fixes-report.md"
COMMAND = "/creo-seo:baseline-ship-fixes"
MAX_ATTEMPTS = 2
DEFAULT_ROUNDS = 3
LOCAL_RESULTS = ("passed", "failed", "live-only")
LIVE_RESULTS = ("passed", "failed", "waiting")
GOOD_CHECKS = ("passing", "none")
CHECK_STATES = (*GOOD_CHECKS, "pending", "failing", "unknown")
MOVED = (f"fixes ship in a fix run, not in the weekly run: use {COMMAND} (`fixes start`)")
_RISKY = (("robots.txt", re.compile(r"robots", re.I)), ("noindex", re.compile(r"noindex", re.I)),
          ("canonical", re.compile(r"canonical", re.I)),
          ("redirect", re.compile(r"redirect", re.I)))
_FORCED = re.compile(
    r"(?<![\w-])(--force[\w-]*|--admin[\w-]*|--no-verify|--skip[\w-]*|--bypass[\w-]*|"
    r"--ignore[\w-]*|--no-checks?|--override[\w-]*|-f)(?![\w-])|\bpush\b.*\s\+\S")
_PR = re.compile(r"^[A-Za-z0-9#][\w#./:-]*$")
_CONSOLE_ACTIONS = ("console.", "indexnow.", "market.")


class FixesError(Exception):
    """A step that cannot be carried out. ``code``: 1 refused, 2 usage, 3 unavailable."""

    def __init__(self, message: str, code: int = 1):
        self.code = code
        super().__init__(message)


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# -- the run file ------------------------------------------------------------

def _dates(contract) -> list[str]:
    """Run dates that hold a fix run, newest first."""
    try:
        base = runstore.runs_dir(contract)
    except runstore.RunStoreError:
        return []
    if not base.is_dir():
        return []
    return sorted((p.name for p in base.iterdir()
                   if re.fullmatch(r"\d{4}-\d{2}-\d{2}", p.name) and (p / STATE_FILE).is_file()),
                  reverse=True)


def active(contract) -> dict | None:
    """The newest run that is not finished."""
    for day in _dates(contract):
        state = runstore.load_json(contract, day, STATE_FILE)
        if state and not state.get("finished_at"):
            return state
    return None


def _save(contract, state: dict) -> None:
    runstore.save_json(contract, state["run_date"], STATE_FILE, state)


def _interactive(resolved, today: str) -> None:
    if approvals.unattended_run(resolved, today):
        raise FixesError("a fix run is interactive only: never in an unattended or scheduled run")


def _run(resolved, today: str) -> dict:
    """The active run, for a step of an interactive session."""
    _interactive(resolved, today)
    state = active(resolved.contract)
    if state is None:
        raise FixesError("no fix run is open: run `fixes start`")
    return state


def _words(text: str | None) -> str:
    words = credentials.redact((text or "").strip())
    if len(words) < 2:
        raise FixesError("--owner-said needs the owner's own words")
    return words


def rounds_limit(resolved) -> int:
    return resolved.effective["policy"].get("fix_rounds", DEFAULT_ROUNDS)


def _attempts(state: dict, item_id: str) -> list[str]:
    return state["items"].get(item_id, {}).get("attempts", [])


def _failed(state: dict, item_id: str, reason: str) -> None:
    entry = state["items"].setdefault(item_id, {})
    entry.setdefault("attempts", []).append(f"round {state['round']}: {reason}")
    entry.pop("result", None)


def stopped(state: dict) -> dict[str, list[str]]:
    """Items that failed twice, with what was tried."""
    return {i: e["attempts"] for i, e in state["items"].items()
            if len(e.get("attempts", [])) >= MAX_ATTEMPTS}


def _run_changes(resolved, state: dict) -> list[dict]:
    """The changes of this run that are not withdrawn."""
    return [c for c in verdict.changes(resolved)
            if c.get("ship_run") == state["run_date"] and not verdict.is_withdrawn(c)]


def _unmerged(resolved, state: dict) -> list[dict]:
    return [c for c in _run_changes(resolved, state)
            if c["id"] not in state["merged_changes"] and c.get("verdict") is None]


# -- git ---------------------------------------------------------------------

def _git(root: Path, *words: str) -> str:
    try:
        done = subprocess.run(["git", *words], cwd=root, capture_output=True, text=True,
                              timeout=60)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise FixesError(f"git could not run: {type(exc).__name__}", 3) from None
    if done.returncode:
        raise FixesError(f"git {words[0]} failed: {done.stderr.strip()[:200]}", 3)
    return done.stdout


def head(contract) -> tuple[str, str]:
    """(commit, branch) of the checkout the engine works in."""
    return (_git(contract.root, "rev-parse", "HEAD").strip(),
            _git(contract.root, "rev-parse", "--abbrev-ref", "HEAD").strip())


def uncommitted(contract) -> list[str]:
    """Changed files outside the engine's own records."""
    top = Path(_git(contract.root, "rev-parse", "--show-toplevel").strip()).resolve()
    records = [p.resolve() for role in ("runs_dir", "ledgers_dir", "action_plan", "plan",
                                        "history", "as_built", "run_record")
               for p in contract.role_paths(role)]
    found = []
    entries = iter(_git(contract.root, "status", "--porcelain", "-z",
                        "--untracked-files=all").split("\0"))
    for entry in entries:
        if not entry:
            continue
        path = (top / entry[3:]).resolve()
        if entry[0] in "RC":
            next(entries, None)  # the old name
        if not any(path == r or path.is_relative_to(r) for r in records):
            found.append(entry[3:])
    return found


# -- what there is to do -----------------------------------------------------

def _stops(resolved, families: list[str], alarms: list[str],
           addresses: str | None = None) -> list[str]:
    """Why a batch on these families may not be fixed now."""
    open_experiments = {c["family"]: c["id"]
                        for c in verdict.experiments(verdict.changes(resolved))
                        if c.get("verdict") is None and not verdict.is_withdrawn(c)}
    out = [f"family {name} has an experiment that is not judged ({open_experiments[name]}): "
           "a fix would spoil its verdict" for name in families if name in open_experiments]
    if alarms and addresses not in alarms:
        out.append("open alarm(s): " + ", ".join(alarms)
                   + "; only a change that addresses one is allowed")
    return out


def gate(resolved, today: str, families: list[str], item_ids: list[str], alarms: list[str],
         addresses: str | None = None) -> list[str]:
    """Why ``changes open --class fix`` is refused; empty when it may open."""
    reasons = []
    not_now = readonly.reason(resolved, today)
    if not_now:
        reasons.append(not_now)
    state = active(resolved.contract)
    if state is None:
        return [*reasons, MOVED]
    if approvals.unattended_run(resolved, today):
        reasons.append("a fix never ships in an unattended run")
    limit = rounds_limit(resolved)
    if state["round"] > limit:
        reasons.append(f"the run used its {limit} round(s): report what is left and finish")
    for item_id, tried in stopped(state).items():
        if item_id in item_ids:
            reasons.append(f"{item_id} failed twice and stops here: {'; '.join(tried)}")
    size = resolved.effective["policy"]["fixes_per_batch"]
    if len(item_ids) > size:
        reasons.append(f"too many items for one batch: {len(item_ids)}, at most {size}")
    return reasons + _stops(resolved, families, alarms, addresses)


def plan(resolved, state: dict | None, alarms: list[str]) -> dict:
    """The batches in order, the owner's items, the console items."""
    current = sorted(actionplan.items(resolved.contract).values(), key=actionplan.sort_key)
    open_now = [i for i in current if i["state"] in actionplan.OPEN_STATES]
    halted = stopped(state) if state else {}
    scope = resolved.effective["policy"]["fix_scope"]
    size = max(1, resolved.effective["policy"]["fixes_per_batch"])
    groups: dict[tuple, list[dict]] = {}
    for item in open_now:
        if item["state"] != "accepted" or item.get("owner_action") or item["kind"] == "console" \
                or item["id"] in halted:
            continue
        family = item.get("family") if scope == "family" else None
        groups.setdefault((item.get("batch"), family), []).append(item)
    batches = []
    for (number, family), found in groups.items():
        for start in range(0, len(found), size):
            chunk = found[start:start + size]
            families = sorted({i["family"] for i in chunk if i.get("family")})
            blocked = _stops(resolved, families, alarms)
            batches.append({"batch": number, "family": family,
                            "items": [i["id"] for i in chunk],
                            "titles": [i["title"] for i in chunk],
                            "risky": risky(chunk),
                            "blocked": "; ".join(blocked) or None})

    def short(items):
        return [{"id": i["id"], "kind": i["kind"], "state": i["state"], "title": i["title"]}
                for i in items]

    return {"batches": batches,
            "owner_items": short(i for i in open_now if i.get("owner_action")),
            "console_items": short(i for i in open_now
                                   if i["kind"] == "console" and not i.get("owner_action")),
            "in_work": short(i for i in open_now if i["state"] in ("in_progress", "shipped")
                             and not i.get("owner_action")),
            "not_accepted_again": [i["id"] for i in open_now if i["state"] == "failed"],
            "stopped": halted}


def risky(items: list[dict], extra: str = "") -> list[str]:
    """The kinds of change a person must be told about first."""
    text = " ".join(f"{i.get('title')} {i.get('verify')} {i.get('effect')} "
                    f"{' '.join(i.get('catalog_ids', []))}" for i in items) + " " + extra
    return [name for name, pattern in _RISKY if pattern.search(text)]


# -- start -------------------------------------------------------------------

def start(resolved, today: str, alarms: list[str], *, split: bool = False,
          unattended: bool = False) -> dict:
    """Open the run, or go on with the one that is not finished."""
    if unattended:
        raise FixesError("a fix run is interactive only: never in an unattended or scheduled run")
    _interactive(resolved, today)
    not_now = readonly.reason(resolved, today)
    if not_now:
        raise FixesError(not_now)
    contract = resolved.contract
    state = active(contract)
    resumed = state is not None
    if state is None:
        current = actionplan.items(contract).values()
        if not any(i["state"] in actionplan.OPEN_STATES for i in current):
            proposed = any(i["state"] == "proposed" for i in current)
            raise FixesError("the action plan is not confirmed: no item is accepted"
                             if proposed or not current else "no accepted item is left to fix")
        state = {"run_date": today, "engine_version": resolved.engine_version,
                 "started_at": _now(), "finished_at": None, "split": split, "round": 1,
                 "baseline": ops.last_baseline(contract, today), "items": {}, "branches": {},
                 "merged_changes": {}, "consoles": [], "rechecks": [], "live_at": None}
        _save(contract, state)
    return {"run_date": state["run_date"], "resumed": resumed, "split": state["split"],
            "round": state["round"], "paused": bool(contract.schedule.get("paused")),
            **plan(resolved, state, alarms)}


# -- the local verification ---------------------------------------------------

def _parse(entries: list[str], allowed: tuple[str, ...]) -> dict[str, tuple[str, str]]:
    """``AP-1=passed:what was seen`` -> {AP-1: (passed, what was seen)}."""
    out = {}
    for entry in entries:
        found = re.fullmatch(r"([A-Za-z]+-\d+)=([a-z-]+)(?::(.*))?", entry.strip(), re.S)
        if not found or found[2] not in allowed:
            raise FixesError(f"--result is ID={'|'.join(allowed)}:what was seen, got {entry!r}", 2)
        out[found[1]] = (found[2], credentials.redact((found[3] or "").strip()))
    return out


def verified_local(resolved, today: str, results: list[str], *, verify: str | None = None,
                   browser: str | None = None) -> dict:
    state = _run(resolved, today)
    contract = resolved.contract
    changes = _unmerged(resolved, state)
    items = [i for c in changes for i in c.get("items", [])]
    if not items:
        raise FixesError("no open fix of this run waits for a local check")
    dirty = uncommitted(contract)
    if dirty:
        raise FixesError("commit first, a check of uncommitted files proves no commit: "
                         + ", ".join(dirty[:10]))
    if contract.repo.get("commands", {}).get("verify") and verify != "passed":
        raise FixesError("repo.commands.verify is declared: run it and pass --verify passed; "
                         "a failing verify is fixed first")
    found = _parse(results, LOCAL_RESULTS)
    missing = [i for i in items if i not in found]
    extra = [i for i in found if i not in items]
    if missing or extra:
        raise FixesError(f"one --result per item of the open fixes; missing: "
                         f"{', '.join(missing) or 'none'}; not in them: "
                         f"{', '.join(extra) or 'none'}", 2)
    bare = [i for i, (_, note) in found.items() if not note]
    if bare:
        raise FixesError(f"say what was seen for: {', '.join(bare)}", 2)
    commit, branch = head(contract)
    record = state["branches"].setdefault(branch, {})
    record["verified"] = {"commit": commit, "at": _now(), "verify": verify or "not declared",
                          "browser": browser or "not seen in a browser",
                          "results": {i: {"state": s, "note": n} for i, (s, n) in found.items()}}
    record.pop("approval", None)
    _save(contract, state)
    failed = [i for i, (s, _) in found.items() if s == "failed"]
    return {"branch": branch, "commit": commit, "failed": failed,
            "live_only": [i for i, (s, _) in found.items() if s == "live-only"],
            "passed": [i for i, (s, _) in found.items() if s == "passed"]}


def take_out(resolved, today: str, item_id: str, reason: str) -> dict:
    """Remove a failed item from its unmerged fix; it goes back to accepted."""
    state = _run(resolved, today)
    if not reason.strip():
        raise FixesError("--reason is required", 2)
    change = next((c for c in _unmerged(resolved, state) if item_id in c.get("items", [])), None)
    if change is None:
        raise FixesError(f"{item_id} is in no unmerged fix of this run")
    rest = [i for i in change["items"] if i != item_id]
    if rest:
        ledgers.append(ledgers.path(resolved.contract, "changes"),
                       {**change, "items": rest}, "changes")
        actionplan.set_state(resolved, [item_id], "accepted", today=today,
                             reason=reason.strip())
    else:
        verdict.withdraw_change(resolved, change["id"], reason=reason, today=today)
    _failed(state, item_id, credentials.redact(reason.strip()))
    _save(resolved.contract, state)
    return {"item": item_id, "change": change["id"], "withdrawn": not rest,
            "stopped": item_id in stopped(state)}


# -- approve, merge, release --------------------------------------------------

def _verified_head(resolved, state: dict) -> tuple[str, str, dict]:
    """(commit, branch, record) when this very commit passed its local check."""
    commit, branch = head(resolved.contract)
    record = state["branches"].get(branch) or {}
    seen = record.get("verified")
    if not seen:
        raise FixesError(f"branch {branch} was not verified locally: run `fixes verified-local`")
    if seen["commit"] != commit:
        raise FixesError(f"the head is {commit[:12]} and {seen['commit'][:12]} was verified: a new "
                         "commit needs `fixes verified-local` and a new approval")
    failed = [i for i, r in seen["results"].items() if r["state"] == "failed"]
    items = [i for c in _unmerged(resolved, state) for i in c.get("items", [])]
    failed = [i for i in failed if i in items]
    if failed:
        raise FixesError(f"failed locally: {', '.join(failed)}; fix them or take them out "
                         "(`fixes take-out`)")
    unchecked = [i for i in items if i not in seen["results"]]
    if unchecked:
        raise FixesError(f"not verified locally: {', '.join(unchecked)}")
    return commit, branch, record


def _question(resolved, state: dict, record: dict, commit: str, pr: str, checks: str) -> dict:
    changes = _unmerged(resolved, state)
    current = actionplan.items(resolved.contract)
    items = [current[i] for c in changes for i in c.get("items", []) if i in current]
    base = resolved.contract.repo.get("pr_target") or resolved.contract.repo["base_branch"]
    try:
        files = _git(resolved.contract.root, "diff", "--name-only", f"{base}...{commit}")
    except FixesError:
        files = ""
    found = risky(items, " ".join(c.get("statement", "") for c in changes) + " " + files)
    seen = record["verified"]["results"]
    live_only = [i for i, r in seen.items() if r["state"] == "live-only"]
    lines = []
    if found:
        lines.append(f"WARNING: this changes {', '.join(found)}")
    lines += [f"Merge {pr} at commit {commit[:12]}?",
              "Batches: " + ", ".join(f"{c['id']} ({c.get('family')})" for c in changes),
              "Items: " + "; ".join(f"{i['id']} {i['title']}" for i in items),
              "Local: " + ", ".join(f"{i} {r['state']}" for i, r in seen.items())
              + f"; verify {record['verified']['verify']}; {record['verified']['browser']}",
              "Only checkable live: " + (", ".join(live_only) or "nothing"),
              f"Checks of the pull request: {checks}"]
    return {"risky": found, "lines": lines}


def _pr(text: str) -> str:
    if not _PR.match(text or ""):
        raise FixesError(f"--pr is a number, reference or address, got {text!r}", 2)
    return text


def question(resolved, today: str, pr: str, checks: str) -> dict:
    """What the owner is shown before they are asked."""
    state = _run(resolved, today)
    commit, _, record = _verified_head(resolved, state)
    return {"commit": commit, **_question(resolved, state, record, commit, _pr(pr), checks)}


def approve_merge(resolved, today: str, *, pr: str, owner_said: str, checks: str) -> dict:
    state = _run(resolved, today)
    words, pr = _words(owner_said), _pr(pr)
    if not _unmerged(resolved, state):
        raise FixesError("no fix of this run waits for a merge")
    commit, branch, record = _verified_head(resolved, state)
    if checks in ("failing", "unknown"):
        raise FixesError(f"the checks are {checks}: nothing is approved on them")
    asked = _question(resolved, state, record, commit, pr, checks)
    record["approval"] = {"pr": pr, "commit": commit, "owner_said": words, "at": _now(),
                          "risky": asked["risky"]}
    _save(resolved.contract, state)
    return {"branch": branch, **record["approval"]}


def command_problem(template: str, key: str = "release") -> str | None:
    """Why a merge or release command may not be run."""
    found = _FORCED.search(template)
    if found:
        return (f"it forces, skips checks or overrides protection ({found[0].strip()}); the "
                "engine never runs such a command")
    if key == "merge" and "{commit}" not in template:
        return ("it does not take {commit}: a commit pushed after the approval could be merged; "
                "use a command that merges only when the head is that commit")
    if re.search(r"(?<![\w-])--auto(?![\w-])", template):
        return "it only queues the merge: the engine could not tell what was merged, or when"
    return None


def _execute(resolved, key: str, values: dict) -> None:
    template = resolved.contract.repo.get("commands", {}).get(key)
    if not template:
        raise FixesError(f"repo.commands.{key} is not declared: the owner does it by hand", 3)
    problem = command_problem(template, key)
    if problem:
        raise FixesError(f"repo.commands.{key} is refused: {problem}")
    try:
        words = shlex.split(template)
        for name, value in values.items():
            words = [w.replace("{" + name + "}", value) for w in words]
        done = subprocess.run(words, cwd=resolved.contract.root, capture_output=True, text=True,
                              timeout=900)
    except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
        raise FixesError(f"repo.commands.{key} could not run: {type(exc).__name__}") from None
    if done.returncode:
        tail = credentials.redact((done.stderr or done.stdout).strip()[-300:])
        raise FixesError(f"repo.commands.{key} failed with exit {done.returncode}: {tail}; "
                         "nothing was recorded")


def merge(resolved, today: str, *, checks: str | None = None, by_hand: bool = False,
          owner_said: str | None = None) -> dict:
    """Run the project's merge command, or keep the owner's word that they merged."""
    state = _run(resolved, today)
    changes = _unmerged(resolved, state)
    if not changes:
        raise FixesError("no fix of this run waits for a merge")
    commit, branch, record = _verified_head(resolved, state)
    approval = record.get("approval")
    if by_hand:
        merged = {"by": "owner", "owner_said": _words(owner_said),
                  "pr": (approval or {}).get("pr")}
    else:
        if not approval or approval["commit"] != commit:
            raise FixesError(f"no approval for commit {commit[:12]}: ask the owner, then "
                             "`fixes approve-merge`")
        if checks not in GOOD_CHECKS:
            raise FixesError(f"the checks are {checks or 'not read'}: merge only when they are "
                             f"{' or '.join(GOOD_CHECKS)}")
        _execute(resolved, "merge", {"pr": approval["pr"], "commit": commit, "branch": branch})
        merged = {"by": "command", "pr": approval["pr"]}
    merged.update(commit=commit, at=_now())
    record["merged"] = merged
    record.pop("approval", None)
    record.pop("released", None)
    for change in changes:
        state["merged_changes"][change["id"]] = {"commit": commit, "branch": branch}
    _save(resolved.contract, state)
    return {"branch": branch, **merged, "changes": [c["id"] for c in changes]}


def _to_release(resolved, state: dict) -> tuple[str, dict]:
    found = [(b, r) for b, r in state["branches"].items()
             if r.get("merged") and not r.get("released")]
    if not found:
        raise FixesError("nothing merged waits for a release")
    return max(found, key=lambda pair: pair[1]["merged"]["at"])


def approve_release(resolved, today: str, owner_said: str) -> dict:
    state = _run(resolved, today)
    words = _words(owner_said)
    branch, record = _to_release(resolved, state)
    record["release_approval"] = {"commit": record["merged"]["commit"], "owner_said": words,
                                  "at": _now()}
    _save(resolved.contract, state)
    return {"branch": branch, **record["release_approval"]}


def release(resolved, today: str, *, by_hand: bool = False, owner_said: str | None = None) -> dict:
    state = _run(resolved, today)
    branch, record = _to_release(resolved, state)
    commit = record["merged"]["commit"]
    if by_hand:
        _words(owner_said)
    else:
        approval = record.get("release_approval")
        if not approval or approval["commit"] != commit:
            raise FixesError("a release needs its own approval: `fixes approve-release`")
        _execute(resolved, "release", {"pr": record["merged"].get("pr") or "", "commit": commit,
                                       "branch": branch})
    record["released"] = {"commit": commit, "at": _now(), "by": "owner" if by_hand else "command"}
    record.pop("release_approval", None)
    _save(resolved.contract, state)
    return {"branch": branch, **record["released"]}


# -- live ---------------------------------------------------------------------

def _back_to_accepted(resolved, state: dict, item_id: str, today: str, reason: str) -> None:
    actionplan.set_state(resolved, [item_id], "failed", today=today, reason=reason) \
        if actionplan.items(resolved.contract)[item_id]["state"] == "shipped" else None
    actionplan.reopen(resolved, item_id, today=today, reason=reason)
    _failed(state, item_id, reason)


def _live_results(text: list[str]) -> dict[str, tuple[str, str, str | None]]:
    out = {}
    for item_id, (kind, note) in _parse(text, LIVE_RESULTS).items():
        until = None
        if kind == "waiting":
            until, _, note = note.partition(":")
            try:
                date.fromisoformat(until)
            except ValueError:
                raise FixesError(f"{item_id}=waiting:YYYY-MM-DD:what is waited for", 2) from None
        if not note:
            raise FixesError(f"{item_id}: say what was seen", 2)
        out[item_id] = (kind, note, until)
    return out


def live(resolved, today: str, results: list[str], *, deployed: str | None = None) -> dict:
    """Confirm the deploy and record what each item's check says on the live site."""
    state = _run(resolved, today)
    contract = resolved.contract
    found = _live_results(results)
    if not found:
        raise FixesError("give --result for each item checked on the live site", 2)
    current = actionplan.items(contract)
    changes = [c for c in verdict.changes(resolved) if c.get("verdict") is None
               and verdict.is_fix(c) and not verdict.is_withdrawn(c)]
    batch = [c for c in changes if set(c.get("items", [])) & set(found)]
    in_batch = {i for c in batch for i in c["items"]}
    for change in batch:
        if change.get("ship_run") == state["run_date"] and \
                change["id"] not in state["merged_changes"]:
            raise FixesError(f"{change['id']} is not merged: nothing of it is live")
        missing = [i for i in change["items"] if i not in found
                   and current.get(i, {}).get("state") in ("in_progress", "shipped")]
        if missing:
            raise FixesError(f"{change['id']}: give a --result for {', '.join(missing)} too", 2)
        if not change.get("live") and not (deployed or "").strip():
            raise FixesError("say how the deploy was confirmed: --deployed TEXT")
    unreleased = contract.repo.get("commands", {}).get("release") and any(
        r.get("merged") and not r.get("released") for r in state["branches"].values())
    if batch and unreleased:
        raise FixesError("repo.commands.release is declared and the merge is not released yet")
    for item_id in found:
        item = current.get(item_id)
        if item is None:
            raise FixesError(f"no action item: {item_id}", 2)
        if item_id not in in_batch and not (item.get("owner_action") or item["kind"] == "console"):
            raise FixesError(f"{item_id} is in no open fix: it ships through `changes open`")
        if item_id not in in_batch and item["state"] != "accepted":
            raise FixesError(f"{item_id} is {item['state']}")
    out = {"verified": [], "failed": [], "waiting": []}

    def keep(item_id: str, kind: str, note: str, until: str | None) -> None:
        entry = state["items"].setdefault(item_id, {})
        entry["result"] = {"state": kind, "note": note, "until": until, "at": _now()}

    for change in batch:
        if not change.get("live"):
            verdict.update_change(resolved, change["id"], today=today, live=today,
                                  note=f"deploy confirmed: {credentials.redact(deployed.strip())}")
            state["live_at"] = time.time()
        shipped = [i for i in change["items"]
                   if actionplan.items(contract)[i]["state"] == "shipped"]
        bad = [i for i in shipped if found.get(i, ("",))[0] == "failed"]
        waiting = [i for i in shipped if found.get(i, ("",))[0] == "waiting"]
        good = [i for i in shipped if found.get(i, ("",))[0] == "passed"]
        if bad and not good and not waiting:
            verdict.grade(resolved, change["id"], today=today, passed=False,
                          note="; ".join(f"{i}: {found[i][1]}" for i in bad))
        elif bad:
            row = ledgers.current(ledgers.path(contract, "changes"))[change["id"]]
            ledgers.append(ledgers.path(contract, "changes"),
                           {**row, "items": [i for i in row["items"] if i not in bad]}, "changes")
        for item_id in bad:
            _back_to_accepted(resolved, state, item_id, today, found[item_id][1])
            out["failed"].append(item_id)
        if good and not waiting:
            verdict.grade(resolved, change["id"], today=today, passed=True,
                          note="; ".join(f"{i}: {found[i][1]}" for i in good))
        elif good:
            actionplan.set_state(resolved, good, "verified", today=today, change_id=change["id"])
        for item_id in good:
            keep(item_id, "passed", found[item_id][1], None)
        for item_id in waiting:
            keep(item_id, "waiting", found[item_id][1], found[item_id][2])
        out["verified"] += good
        out["waiting"] += waiting
    for item_id, (kind, note, until) in found.items():
        if item_id in in_batch:
            continue
        if kind == "failed":
            _failed(state, item_id, note)
        else:
            if kind == "passed":
                actionplan.set_state(resolved, [item_id], "verified", today=today, note=note)
            keep(item_id, kind, note, until)
        out["verified" if kind == "passed" else kind].append(item_id)
    out["stopped"] = stopped(state)
    _save(contract, state)
    return out


# -- consoles -----------------------------------------------------------------

def approve_consoles(resolved, today: str, actions: list[str], owner_said: str) -> dict:
    """One approval per listed action, all with the owner's one answer."""
    state = _run(resolved, today)
    words = _words(owner_said)
    not_live = [c["id"] for c in _run_changes(resolved, state) if not c.get("live")]
    if not_live:
        raise FixesError(f"console work follows the live check; not live yet: "
                         f"{', '.join(not_live)}")
    approved, refused = [], []
    for entry in actions:
        action, _, target = entry.partition("=")
        if action in approvals.FLOOR or action not in approvals.ACTIONS \
                or not action.startswith(_CONSOLE_ACTIONS):
            reason = approvals.FLOOR.get(action, "not a console action the engine may do")
            refused.append({"action": action, "target": target, "reason": reason})
            continue
        decision = approvals.decide(resolved, action, target, today=today)
        if decision.code == 1:
            refused.append({"action": action, "target": target, "reason": decision.reason})
            continue
        row = {"action": action, "target": approvals.normalize_target(target),
               "owner_said": words, "at": _now()}
        state["consoles"] = [c for c in state["consoles"]
                             if (c["action"], c["target"]) != (row["action"], row["target"])]
        state["consoles"].append(row)
        approved.append(row)
    _save(resolved.contract, state)
    return {"approved": approved, "refused": refused}


def console_approved(contract, action: str, target: str | None, today: str) -> bool:
    """Was this very action approved in the open fix run of an interactive session?"""
    state = active(contract)
    if state is None or not target or runstore.unattended(contract, today):
        return False
    wanted = (action, approvals.normalize_target(target))
    return any((row["action"], row["target"]) == wanted for row in state["consoles"])


# -- the scoped second audit --------------------------------------------------

def _touched(resolved, state: dict) -> dict[str, dict]:
    """Every action item this run shipped or checked."""
    ids = set(state["items"])
    ids.update(i for c in verdict.changes(resolved) if c.get("ship_run") == state["run_date"]
               for i in c.get("items", []))
    current = actionplan.items(resolved.contract)
    return {i: current[i] for i in sorted(ids, key=actionplan.number) if i in current}


def _register(contract, state: dict) -> dict:
    if not state.get("baseline"):
        return {}
    return runstore.load_json(contract, state["baseline"], baseline.REGISTER_FILE) or {}


def _findings_of(item: dict, register: dict) -> list[dict]:
    wanted = set(item.get("findings", []))
    return [f for f in [*register.get("findings", []), *register.get("unverified", [])]
            if f["id"] in wanted]


def recheck_plan(resolved, state: dict, today: str) -> list[str]:
    """The commands of every baseline step the shipped fixes touch."""
    register = _register(resolved.contract, state)
    steps = {"site"}
    for item in _touched(resolved, state).values():
        steps.update(source.get("step", finding["step"]) for finding in
                     _findings_of(item, register) for source in finding.get("sources") or [finding])
    return [f"{name}: {baseline.commands(name, today)}" for name in baseline.STEP_NAMES
            if name in steps and name not in ("contract", "codebase")]


def recheck(resolved, today: str) -> dict:
    """Compare what was read since the fixes went live with the baseline register."""
    state = _run(resolved, today)
    contract = resolved.contract
    not_live = [c["id"] for c in _run_changes(resolved, state) if not c.get("live")]
    if not_live:
        raise FixesError(f"not live yet: {', '.join(not_live)}")
    since = (state.get("live_at") or 0) - 1
    folder = runstore.run_dir(contract, today)
    rows, audits = baseline._read_findings(contract, today)

    def fresh(relative: str) -> bool:
        path = folder / relative
        return path.is_file() and path.stat().st_mtime >= since

    audits = {name: doc for name, doc in audits.items() if fresh(f"checks/{name}")}

    def source_fresh(source: str | None) -> bool:
        if source == "checks/audit":
            return bool(audits)
        return bool(source) and fresh(source)

    rows = [r for r in rows if source_fresh(r.get("source"))]
    checks = [p for p in (folder / "checks").glob("*.json")
              if p.name not in baseline.ROUTINE_CHECKS and p.stat().st_mtime >= since]
    if not checks:
        raise FixesError("nothing was read since the fixes went live; run first: "
                         + " | ".join(recheck_plan(resolved, state, today)))
    found = baseline._merge_rows(rows)
    register = _register(contract, state)
    old = [*register.get("findings", []), *register.get("unverified", [])]
    known = {baseline._group_key(f) for f in old}
    now = {baseline._group_key(f): f for f in found}
    touched = _touched(resolved, state)
    out = {"proved": [], "not_fixed": [], "not_read_again": [], "new": [], "waiting": []}

    def read_again(finding: dict) -> bool:
        for source in finding.get("sources") or [finding]:
            seen = {**finding, **source}
            if seen.get("source") == "checks/audit":
                if not any(seen.get("check") in d.get("checks_run", []) for d in audits.values()):
                    return False
            elif seen.get("source") == baseline.ADDED_FILE \
                    or not source_fresh(seen.get("source")):
                # What a person read by hand is not "gone" because nobody wrote it again.
                return False
        return True

    for item_id, item in touched.items():
        findings = _findings_of(item, register)
        still = [now[k] for f in findings if (k := baseline._group_key(f)) in now]
        result = state["items"].get(item_id, {}).get("result", {})
        if result.get("state") == "waiting":
            out["waiting"].append({"id": item_id, "until": result.get("until")})
        elif still and item["state"] in ("verified", "shipped", "failed"):
            reason = f"the re-check still reports: {still[0]['message']}"
            _back_to_accepted(resolved, state, item_id, today, reason)
            out["not_fixed"].append({"id": item_id, "reason": reason})
        elif item["state"] == "accepted" and _attempts(state, item_id):
            out["not_fixed"].append({"id": item_id, "reason": _attempts(state, item_id)[-1]})
        elif item["state"] == "verified" and findings and all(map(read_again, findings)):
            out["proved"].append(item_id)
        elif item["state"] == "verified":
            out["not_read_again"].append(item_id)
    families = {i.get("family") for i in touched.values()}
    covered = [i for i in actionplan.items(contract).values() if i["state"] != "dropped"]
    new = [f for f in found if baseline._group_key(f) not in known and f["level"] != "info"
           and not any(actionplan._covers(i, f, baseline.problem(f)) for i in covered)]
    for finding in new:
        out["new"].append({"id": finding["id"], "message": finding["message"],
                           "family": finding.get("family"),
                           "regression": finding.get("family") in families})
    if new:
        runstore.save_json(contract, today, RECHECK_FILE, {"findings": new})
        added = actionplan.propose(resolved, today=today, run_date=today,
                                   register={"findings": new})["added"]
        out["proposed"] = [i["id"] for i in added]
    again = [r for r in out["not_fixed"] if r["id"] not in stopped(state)]
    if again or out["new"]:
        state["round"] += 1
    state["rechecks"].append({"run_date": today, "at": time.time(), **out})
    _save(contract, state)
    return {**out, "round": state["round"], "rounds_left":
            max(0, rounds_limit(resolved) - state["round"] + 1), "stopped": stopped(state)}


# -- finish and status --------------------------------------------------------

def _gaps(resolved, state: dict, today: str) -> list[str]:
    contract = resolved.contract
    out = []
    current = actionplan.items(contract)
    for change in _run_changes(resolved, state):
        if change.get("verdict") is not None:
            continue
        open_ids = [i for i in change["items"]
                    if state["items"].get(i, {}).get("result", {}).get("state") != "waiting"
                    and current.get(i, {}).get("state") != "verified"]
        if open_ids:
            out.append(f"{change['id']} is not checked live: {', '.join(open_ids)} "
                       "(merge and `fixes live`, or `changes withdraw`)")
    if state["merged_changes"] and (not state["rechecks"]
                                    or state["rechecks"][-1]["at"] < (state.get("live_at") or 0)):
        out.append("the second audit is missing: `fixes recheck`")
    report = runstore.run_dir(contract, state["run_date"]) / REPORT
    if not report.is_file() or not report.read_text(encoding="utf-8", errors="replace").strip():
        out.append(f"the report is missing: {report}")
    return out


def finish(resolved, today: str) -> dict:
    state = _run(resolved, today)
    gaps = _gaps(resolved, state, today)
    if gaps:
        raise FixesError("not finished: " + "; ".join(gaps))
    state["finished_at"] = _now()
    _save(resolved.contract, state)
    return {"run_date": state["run_date"], "finished_at": state["finished_at"],
            "waiting": {i: e["result"]["until"] for i, e in state["items"].items()
                        if e.get("result", {}).get("state") == "waiting"},
            "stopped": stopped(state),
            "open": [i["id"] for i in actionplan.open_items(resolved.contract)]}


def _next_step(resolved, state: dict, today: str, found: dict) -> str:
    unmerged = _unmerged(resolved, state)
    if unmerged:
        try:
            commit, _, record = _verified_head(resolved, state)
        except FixesError as exc:
            if "not verified" in str(exc) or "new commit" in str(exc):
                ready = [b for b in found["batches"] if not b["blocked"]]
                return ("fix the remaining batches, commit, check locally: `fixes verified-local`"
                        if ready else "check locally: `fixes verified-local`")
            return str(exc)
        if (record.get("approval") or {}).get("commit") != commit:
            return "push, open the pull request, ask the owner: `fixes approve-merge`"
        return "`fixes merge`"
    if any(not c.get("live") for c in _run_changes(resolved, state)):
        return "confirm the deploy and check each item live: `fixes live`"
    ready = [b for b in found["batches"] if not b["blocked"]]
    if ready and state["round"] <= rounds_limit(resolved):
        return f"fix the next batch: {', '.join(ready[0]['items'])}"
    if state["merged_changes"] and (not state["rechecks"]
                                    or state["rechecks"][-1]["at"] < (state.get("live_at") or 0)):
        return "console work, then `fixes recheck`"
    return "write the report, then `fixes finish`"


def status(resolved, today: str, alarms: list[str]) -> dict:
    """Where the run stands; also answers when none is open."""
    contract = resolved.contract
    state = active(contract)
    if state is None:
        days = _dates(contract)
        return {"run": None, "last_finished": days[0] if days else None,
                "next": f"`fixes start` ({COMMAND})", **plan(resolved, None, alarms)}
    found = plan(resolved, state, alarms)
    return {"run": state["run_date"], "round": state["round"], "split": state["split"],
            "changes": [{"id": c["id"], "family": c.get("family"), "items": c["items"],
                         "merged": c["id"] in state["merged_changes"], "live": c.get("live")}
                        for c in _run_changes(resolved, state)],
            "branches": state["branches"], "consoles": state["consoles"],
            "results": state["items"], "next": _next_step(resolved, state, today, found), **found}
