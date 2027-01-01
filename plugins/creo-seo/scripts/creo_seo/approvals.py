"""Dated owner approvals and the caps on external actions.

Rules enforced here (PROJECT-CONTRACT.md section 7): an action on the engine
floor, or outside the grantable vocabulary, is refused whatever the approvals
file says; built-in caps are counted in the console-actions ledger; an
approval can only tighten a cap; a record that is broad, expired, superseded,
future-dated or malformed never matches; an action that is not allowed is
never written to the ledger as done (a line with result "refused" counts
towards nothing). The owner's explicit yes for one named action in an
interactive session stands in for a missing record, never for anything else.
"""

from __future__ import annotations

import os
import re
import tomllib
from dataclasses import asdict, dataclass, field, replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from . import credentials, ledgers, minischema, readonly, runstore

CAPS_FILE = Path(__file__).resolve().parents[2] / "reference" / "action-caps.toml"
ACTION_DATE_HELP = ("default: the UTC date; only it or the day before is accepted "
                    "(CREO_SEO_TEST_CLOCK=1 lifts this: tests only)")


_CRAWL_LIMITS = (re.compile(r"\bmax_pages=\d+\b"), re.compile(r"\bspeed=[\w./-]+"))


def _ask(what: str) -> dict:
    return {"default": "ask", "what": what}


ACTIONS: dict[str, dict] = {
    "console.sitemap.submit": _ask("submit a sitemap"),
    "console.sitemap.delete_stale": _ask("remove a stale sitemap entry that answers 404"),
    "console.request_indexing": _ask("request indexing of a hand-written page"),
    "console.validate_fix": _ask("press Validate fix"),
    "console.bing.submit_url": _ask("submit a URL to Bing"),
    "console.bing.recheck": _ask("ask Bing to check again"),
    "indexnow.ping": _ask("ping IndexNow with changed URLs"),
    "market.project.create": _ask("create a project in the market data service"),
    "market.keywords.track": _ask("add tracked searches in the market data service"),
    "market.competitors.set": _ask("set the competitors in the market data service"),
    "market.crawl.schedule": _ask("schedule the market data service's crawl of the site"),
    "market.ai_report.create": _ask("create an AI-visibility report in the market data service"),
    "market.ai_prompts.set": _ask("set the prompts of an AI-visibility report"),
    "panel.run": {"default": "allowed_monthly", "what": "run the prompt panel"},
    "paid.api_call": {"default": "policy", "what": "call a paid API"},
}

FLOOR: dict[str, str] = {
    "floor.merge": "The engine never merges or releases without the owner's approval of that "
                   "exact commit in an interactive session, and only through `fixes merge` and "
                   "`fixes release`.",
    "floor.protected_push": "The engine never pushes a protected branch.",
    "floor.production_write": "The engine never migrates or writes to production.",
    "floor.url_removal": "The engine never requests a URL removal.",
    "floor.property_or_user_change": "The engine never changes properties, users or verification.",
    "floor.crawl_rate": "The engine never lowers a crawl rate.",
    "floor.sign_in": "The engine never signs in or enters a credential.",
    "floor.outreach_send": "The engine never sends or submits outreach or listings.",
    "floor.indexing_api_ineligible": "The engine never calls the Indexing API for pages "
                                     "without eligible structured data.",
    "floor.sitemap_delete_live": "The engine never deletes a live sitemap.",
    "floor.edge_config_write": "The engine never changes CDN, DNS or firewall configuration.",
    "floor.market_delete": "The engine never deletes a project, a report or tracked data in a "
                           "market data service.",
}


class ApprovalsError(Exception):
    """The approvals file exists but cannot be read."""

    code = 2


class ApprovalRefused(Exception):
    """An action that is not allowed was about to be recorded; nothing was written."""

    def __init__(self, decision: "Decision"):
        self.decision = decision
        self.code = decision.code
        super().__init__(decision.reason)


@dataclass
class Decision:
    allowed: bool
    code: int  # 0 allowed, 1 refused, 4 needs the owner's approval
    reason: str
    approval_id: str | None = None
    conditions: list[str] = field(default_factory=list)
    cap: dict | None = None
    owner_said: str | None = None  # set only for a session permission
    # Set for an action with a repeat window, when the target is in the ledger.
    last_done: str | None = None
    allowed_again: str | None = None

    def as_dict(self) -> dict:
        return asdict(self)


def real_date_or_refuse(today: str) -> None:
    """The date of an external action is the real UTC date or the day before it.

    A chosen date would reset a daily cap, pass a repeat window or revive an
    expired approval. The day before covers a run that crosses midnight. Every
    command that sends or records an external action calls this before it
    writes anything.
    """
    if os.environ.get("CREO_SEO_TEST_CLOCK") == "1":
        return
    now = datetime.now(timezone.utc).date()
    if today not in (now.isoformat(), (now - timedelta(days=1)).isoformat()):
        raise ApprovalsError("the date of an external action is the real date")


def load(contract) -> list[dict]:
    """Every record of the approvals file, dates as ISO text.

    Each carries ``problems``: a record with any problem never matches.
    """
    path = contract.role_path("approvals")
    if path is None or not path.exists():
        return []
    try:
        with path.open("rb") as handle:
            data = tomllib.load(handle)
    except (tomllib.TOMLDecodeError, UnicodeDecodeError, OSError) as exc:
        raise ApprovalsError(f"{path}: cannot read the approvals file: {exc}") from None
    schema = minischema.load_schema("approvals")
    records = data.get("approval", [])
    stray = sorted(set(data) - {"approval"})
    if not isinstance(records, list) or stray:
        raise ApprovalsError(f"{path}: expected only [[approval]] records")
    out = [_record_with_problems(item, schema) for item in records]
    ids = [r.get("id") for r in out]
    for item in out:
        if item.get("id") and ids.count(item["id"]) > 1:
            item["problems"].append("id: used by more than one record")
    return out


def _record_with_problems(item, schema: dict) -> dict:
    if not isinstance(item, dict):
        return {"problems": ["(record): expected a table"]}
    record = {k: v.isoformat() if isinstance(v, date) else v for k, v in item.items()}
    one = {"$ref": "#/$defs/approval", "$defs": schema["$defs"]}
    problems = [f"{p.path or '(record)'}: {p.message}"
                for p in minischema.errors(minischema.validate(record, one))]
    action = record.get("action")
    if isinstance(action, str) and action not in ACTIONS:
        problems.append(f"action: {action!r} is not a grantable action; a broad go-ahead "
                        "is not an approval")
    record["problems"] = problems
    return record


def valid_for(records: list[dict], action: str, today: str) -> list[dict]:
    """Matching records that count today, newest first."""
    superseded = set()
    for record in records:
        replaces = record.get("supersedes")
        if isinstance(replaces, list) and str(record.get("date", "")) <= today:
            superseded.update(x for x in replaces if isinstance(x, str))
    found = [r for r in records
             if not r["problems"] and r["action"] == action and r["date"] <= today
             and (r.get("expires") is None or r["expires"] >= today)
             and r["id"] not in superseded]
    return sorted(found, key=lambda r: (r["date"], r["id"]), reverse=True)


def normalize_target(target: str) -> str:
    """One spelling per target, so a repeat cannot pass as a new one."""
    text = target.strip()
    if "://" not in text:
        return text
    parts = urlsplit(text)
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path or "/",
                       parts.query, ""))


def _load_caps() -> dict:
    with CAPS_FILE.open("rb") as handle:
        return tomllib.load(handle)


def _day(entry: dict) -> str:
    return str(entry.get("at", ""))[:10]


def _used(entries: list[dict], scope: str, today: str, run_date: str) -> int:
    """How many earlier actions count towards a per_run, per_day or per_month cap."""
    if scope == "per_day":
        return sum(_day(e) == today for e in entries)
    if scope == "per_month":
        return sum(_day(e)[:7] == today[:7] for e in entries)
    # Today's actions count too: naming another run date must not reset the cap.
    return sum(e.get("run_date") == run_date or _day(e) == today for e in entries)


def _count_limit(entries, limits: dict, today: str, run_date: str, source: str):
    """(refusal text or None, numbers) for the count caps in ``limits``."""
    numbers = {}
    for scope, limit in limits.items():
        used = _used(entries, scope, today, run_date)
        numbers[scope] = {"limit": limit, "used": used, "source": source}
        if used >= limit:
            return f"{source} cap reached: {used} of {limit} {scope.replace('_', ' ')}", numbers
    return None, numbers


def _last_done(entries, target: str) -> date | None:
    """The latest date the ledger holds for this target."""
    found = []
    for entry in entries:
        if normalize_target(str(entry.get("target", ""))) != target:
            continue
        try:
            found.append(date.fromisoformat(_day(entry)))
        except ValueError:
            continue
    return max(found, default=None)


def _target_repeat(action: str, last: date, days: int, today: str) -> str | None:
    again = last + timedelta(days=days)
    if date.fromisoformat(today) >= again:
        return None
    done = "requested" if action == "console.request_indexing" else "done"
    return (f"already {done} for this target on {last}; allowed again on {again} "
            f"(once per {days} day(s))")


def _built_in(resolved, action, target, entries, today, run_date):
    """(refusal text or None, numbers, the repeat-window dates of the target)."""
    rule = dict(_load_caps().get(action, {}))
    for scope, limit in rule.items():
        if isinstance(limit, str):
            rule[scope] = resolved.effective["policy"][limit.removeprefix("policy.")]
    days = rule.pop("per_target_days", None)
    refusal, numbers = _count_limit(entries, rule, today, run_date, "built-in")
    window = {}
    if days is not None:
        numbers["per_target_days"] = days
        last = _last_done(entries, target)
        if last is not None:
            window = {"last_done": last.isoformat(),
                      "allowed_again": (last + timedelta(days=days)).isoformat()}
            refusal = refusal or _target_repeat(action, last, days, today)
    return refusal, numbers, window


def window_lines(action: str, cap: dict | None, last_done: str | None,
                 allowed_again: str | None, today: str) -> list[str]:
    """What a check or preview of an indexing request says about its repeat window."""
    if action != "console.request_indexing" or not cap or "per_target_days" not in cap:
        return []
    lines = [f"repeat window: once per target per {cap['per_target_days']} day(s)"]
    if last_done:
        lines.append(f"last requested on {last_done}, the window ended on {allowed_again}"
                     if today >= allowed_again else
                     f"last requested on {last_done}, allowed again on {allowed_again}")
    else:
        lines.append("no earlier request for this target is in the ledger")
    return lines


def decide(resolved, action: str, target: str, *, today: str,
           run_date: str | None = None) -> Decision:
    """May this action run now? Floor, read-only start, caps, approvals, default."""
    if action in FLOOR or action not in ACTIONS:
        sentence = FLOOR.get(action, "Not a grantable action: the engine never does it.")
        return Decision(False, 1, f"{sentence} No approval can grant it.")
    date.fromisoformat(today)
    not_now = readonly.action_reason(resolved, action, today)
    if not_now:
        return Decision(False, 1, not_now)
    target = normalize_target(target)
    if not target:
        return Decision(False, 1, "a target is required")
    if action == "market.crawl.schedule" and not all(p.search(target) for p in _CRAWL_LIMITS):
        return Decision(False, 1, "the target of a crawl schedule names its page cap and crawl "
                                  'speed, such as "www.example.com max_pages=500 speed=1"')
    run_date = run_date or today
    records = valid_for(load(resolved.contract), action, today)
    paid = resolved.effective["policy"].get("paid_api", "ask") if action == "paid.api_call" else None
    if paid == "never":
        return Decision(False, 1, "policy.paid_api is never: no paid call is made")
    ledger = ledgers.path(resolved.contract, "console-actions")
    # A refusal line records that nothing happened: it uses up no cap and no repeat window.
    entries = [e for e in ledgers.read_all(ledger)
               if e.get("action") == action and e.get("result") != "refused"]
    refusal, numbers, window = _built_in(resolved, action, target, entries, today, run_date)
    if refusal:
        return Decision(False, 1, refusal, cap=numbers, **window)
    decision = _judge(action, paid, records, entries, numbers, today, run_date)
    return replace(decision, **window)


def _judge(action, paid, records, entries, numbers, today, run_date) -> Decision:
    """Approvals, then the default, once no cap refuses."""
    if paid not in (None, "capped"):
        return Decision(False, 4, "needs the owner's approval: policy.paid_api asks before "
                                  "every paid call", cap=numbers or None)
    if paid == "capped":
        records_capped = [r for r in records if "max_per_month" in r]
        if not records_capped:
            return Decision(False, 4, "needs the owner's approval: policy.paid_api is capped "
                                      "and no approval carries max_per_month")
    if not records:
        if ACTIONS[action]["default"] == "allowed_monthly":
            return Decision(True, 0, "allowed once a month without an approval", cap=numbers)
        return Decision(False, 4, "needs the owner's approval", cap=numbers or None)
    return _decide_approved(records, entries, numbers, today, run_date)


def _decide_approved(records, entries, numbers, today, run_date) -> Decision:
    """Apply the tightest number of every valid record; report the newest one."""
    newest = records[0]
    limits = {}
    for scope in ("per_run", "per_day", "per_month"):
        values = [r[f"max_{scope}"] for r in records if f"max_{scope}" in r]
        if values:
            limits[scope] = min(values)
    refusal, own = _count_limit(entries, limits, today, run_date, "approval")
    cap = {"limit_text": newest["limit"], **numbers, **{f"approval_{k}": v for k, v in own.items()}}
    conditions = [r["conditions"] for r in records if r.get("conditions")]
    if refusal:
        return Decision(False, 1, refusal, newest["id"], conditions, cap)
    return Decision(True, 0, f"approved by {newest['id']}", newest["id"], conditions, cap)


def unattended_run(resolved, run_date: str) -> bool:
    """CREO_SEO_UNATTENDED=1, or a run of that date was started --unattended."""
    return (os.environ.get("CREO_SEO_UNATTENDED") == "1"
            or runstore.unattended(resolved.contract, run_date))


def decide_with_session(resolved, action: str, target: str, *, today: str,
                        run_date: str | None = None,
                        owner_said: str | None = None) -> Decision:
    """decide, plus the owner's yes given in an interactive session.

    It applies only when decide answers 4 (needs approval), so the floor, caps
    and refusals stand. It needs the owner's words and is never taken in an
    unattended run: CREO_SEO_UNATTENDED=1, or a state file of the run the action
    belongs to (``run_date``, else today's) says unattended.
    """
    decision = decide(resolved, action, target, today=today, run_date=run_date)
    if owner_said is None or decision.code != 4:
        return decision
    words = credentials.redact(owner_said.strip())
    problem = None
    if unattended_run(resolved, run_date or today):
        problem = "--owner-said is never accepted in an unattended run"
    elif len(words) < 2:
        problem = "--owner-said needs the owner's own words"
    if problem:
        return replace(decision, reason=f"{decision.reason}; {problem}")
    return replace(decision, allowed=True, code=0, owner_said=words,
                   reason="permission given by the owner in this session")


def record(resolved, action: str, target: str, result: str, *, approval_id: str | None,
           run_date: str | None, note: str = "", at: str | None = None,
           owner_said: str | None = None) -> dict:
    """Append one external action to the console-actions ledger.

    The action must still be allowed; otherwise ApprovalRefused is raised and
    nothing is written.
    """
    at = at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    today = at[:10]
    ledger = ledgers.path(resolved.contract, "console-actions")
    with ledgers.locked(ledger.parent):
        decision = decide_with_session(resolved, action, target, today=today,
                                       run_date=run_date, owner_said=owner_said)
        if not decision.allowed:
            raise ApprovalRefused(decision)
        if approval_id and approval_id not in {
                r["id"] for r in valid_for(load(resolved.contract), action, today)}:
            raise ApprovalRefused(Decision(
                False, 4, f"{approval_id} is not a valid approval for {action}"))
        entry = {"at": at, "action": action, "target": normalize_target(target),
                 "result": result, "approval": approval_id or decision.approval_id,
                 "run_date": run_date or today, "note": note}
        if decision.owner_said:
            quoted = f'owner said: "{decision.owner_said}"'
            entry.update(approval="session", note="; ".join(filter(None, [note, quoted])))
        ledgers.append(ledger, entry, "console-actions")
    return entry
