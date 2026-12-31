"""One console action: floor, preconditions, approval, execution, record.

Rules enforced here: an action on the floor or outside the vocabulary is
refused by name; an action runs only when its preconditions pass AND
approvals.decide allows it; nothing is written to the ledger for a refused
action unless the caller asks for a refusal line, which is stored with result
"refused"; approvals never counts such a line towards a cap or repeat window.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

from .. import approvals, credentials, ledgers, readonly
from ..collectors import Unavailable, require_module
from ..collectors import gsc
from . import preconditions

RECIPE_FILE = (Path(__file__).resolve().parents[3]
               / "reference" / "console-recipes" / "console-actions.md")
WRITE_SCOPE = "https://www.googleapis.com/auth/webmasters"
ELSEWHERE = {"panel.run": "run by the GEO workflow", "paid.api_call": "made by the data workflow"}
RESULTS = ("ok", "failed")

# What a script cannot verify and the agent must, before it clicks.
AGENT_CONDITIONS = {
    "console.sitemap.submit": ["the property on screen is the one in the contract"],
    "console.sitemap.delete_stale": ["the property on screen is the one in the contract"],
    "console.request_indexing": [
        "the page went live since the last run and is listed in a sitemap",
        "the console does not already report the URL as on the index"],
    "console.validate_fix": ["the cause is named and the fix is released",
                             "no validation of this group is already running"],
    "console.bing.submit_url": ["the URL is new or changed since its last submission",
                                "the remaining quota was read first"],
    "console.bing.recheck": ["the cause is fixed, released and verified on affected URLs"],
    "market.project.create": [
        "the project is for the contract's own host; nothing is imported or connected"],
    "market.keywords.track": [
        "the project on screen is the contract's host; the searches are those of the plan"],
    "market.competitors.set": ["every competitor is listed in [market].competitors"],
    "market.ai_report.create": [
        "the brand and competitors are the site and [market].competitors",
        "the checks a month of the planned prompts fit the cap"],
    "market.ai_prompts.set": [
        "the prompts are those of the prompt panel file, each under the length limit"],
    "market.crawl.schedule": [
        "the page cap and crawl speed are those of the target; the speed is not raised",
        "the schedule is outside the site's busy hours"],
}


def is_script(contract, action: str) -> bool:
    """True when the engine itself performs the action."""
    if action == "indexnow.ping":
        return True
    if action != "console.sitemap.submit":
        return False
    source = contract.source("sitemaps_status") or {}
    return source.get("access") == "api" and "bing" not in str(source.get("provider", "")).lower()


def mode_of(contract, action: str) -> str:
    if action in ELSEWHERE:
        return "other"
    return "script" if is_script(contract, action) else "browser"


def recipe(action: str) -> str | None:
    """The section of console-actions.md whose heading names the action."""
    if not RECIPE_FILE.is_file():
        return None
    for section in re.split(r"(?m)^(?=## )", RECIPE_FILE.read_text(encoding="utf-8")):
        if section.startswith("## ") and f"`{action}`" in section.splitlines()[0]:
            return section.strip()
    return None


def exact_call(contract, action: str, target: str) -> str | None:
    """The request a script action will send; secrets are never part of it."""
    if not is_script(contract, action):
        return None
    if action == "indexnow.ping":
        return ("POST https://api.indexnow.org/indexnow "
                + json.dumps({"host": target.split("/")[2] if "://" in target else None,
                              "key": "[redacted]", "urlList": [target]}))
    prop = (contract.source("sitemaps_status") or {}).get("property") or (
        contract.source("search_performance") or {}).get("property")
    return f"search console API sitemaps.submit(siteUrl={prop!r}, feedpath={target!r})"


def floor_refusal(action: str) -> str | None:
    """Why this name can never be an action, or None for a grantable one."""
    if action in approvals.ACTIONS:
        return None
    sentence = approvals.FLOOR.get(action, "Not a grantable action: the engine never does it.")
    return f"{action}: {sentence} No approval can grant it."


def target_of(contract, action: str, target: str | None, group: str | None = None) -> str:
    """One spelling per target. A Validate Fix is counted per reason group."""
    if action == "console.validate_fix" and group:
        if target and target.strip() != group:
            raise ValueError("for console.validate_fix the target is the reason group: "
                             "omit --target or pass the same value as --group")
        return group
    text = (target or "").strip()
    if not text:
        raise ValueError("--target is required")
    return preconditions.absolute(contract, text)


def evaluate(resolved, action: str, target: str | None, *, today: str,
             run_date: str | None = None, group: str | None = None,
             verified: list[str] | None = None, since: str | None = None,
             changed_file: Path | None = None, owner_said: str | None = None) -> dict:
    """Everything a preview shows. Writes nothing."""
    contract = resolved.contract
    out = {"action": action, "target": target, "today": today, "preconditions": [],
           "decision": None, "allowed": False, "code": 1, "reason": ""}
    refusal = floor_refusal(action)
    if refusal:
        out["reason"] = refusal
        out["preconditions"] = [preconditions.finding(
            "floor", False, refusal, action, catalog_id="PRC-01")]
        return out
    out["target"] = target_of(contract, action, target or group, group)
    not_now = readonly.action_reason(resolved, action, today)
    if not_now:  # refused before anything is requested from anywhere
        out["reason"] = not_now
        return out
    out["mode"] = mode_of(contract, action)
    out["exact_call"] = exact_call(contract, action, out["target"])
    out["recipe"] = None if out["mode"] == "script" else recipe(action)
    out["agent_conditions"] = AGENT_CONDITIONS.get(action, [])
    ctx = preconditions.Context(resolved, action, out["target"], today, group=group,
                                verified=verified or [], since=since, changed_file=changed_file)
    try:
        out["preconditions"] = preconditions.check(ctx)
    except preconditions.SourceUnavailable as exc:
        raise Unavailable(str(exc)) from None
    decision = approvals.decide_with_session(
        resolved, action, out["target"], today=today, run_date=run_date, owner_said=owner_said)
    out["decision"] = decision.as_dict()
    if not preconditions.passed(out["preconditions"]):
        failed = [f["message"] for f in out["preconditions"] if f["level"] == "fail"]
        out["reason"] = "preconditions not met: " + "; ".join(failed)
        return out
    out.update(allowed=decision.allowed, code=decision.code, reason=decision.reason)
    return out


def timestamp(today: str) -> str:
    return f"{today}T{datetime.now(timezone.utc).strftime('%H:%M:%SZ')}"


def log_refusal(resolved, action: str, target: str | None, reason: str, *, today: str,
                run_date: str | None = None) -> dict:
    """Write one line with result "refused"; it counts towards no cap."""
    entry = {"at": timestamp(today), "action": action,
             "target": (target or "").strip() or "-", "result": "refused", "approval": None,
             "run_date": run_date or today, "note": credentials.redact(reason)}
    ledgers.append(ledgers.path(resolved.contract, "console-actions"), entry, "console-actions")
    return entry


# -- sitemap submission through the API --------------------------------------

def write_service(source: dict):
    """A Search Console service with write scope; libraries are imported here only."""
    name = source.get("credentials_env") or gsc.DEFAULT_ENVS[0]
    legacy = () if source.get("credentials_env") else gsc.DEFAULT_ENVS[1:]
    secret = credentials.get(name, legacy=legacy)
    if not secret:
        raise Unavailable(f"credential {name} is not set")
    accounts = require_module("google.oauth2.service_account", gsc.PACKAGES)
    discovery = require_module("googleapiclient.discovery", gsc.PACKAGES)
    try:
        if secret.lstrip().startswith("{"):
            creds = accounts.Credentials.from_service_account_info(
                json.loads(secret), scopes=[WRITE_SCOPE])
        else:
            creds = accounts.Credentials.from_service_account_file(secret, scopes=[WRITE_SCOPE])
        return discovery.build("searchconsole", "v1", credentials=creds, cache_discovery=False)
    except Exception as exc:  # library errors can echo the credential: keep the type only
        raise Unavailable(f"cannot use the credential named by {name} "
                          f"({type(exc).__name__})") from None


def submit_sitemap(resolved, outcome: dict, *, today: str, run_date: str | None) -> dict:
    """Send an allowed sitemap submission and record what the API answered."""
    contract = resolved.contract
    source = contract.source("sitemaps_status") or {}
    prop = gsc.property_of(contract, "sitemaps_status")
    service = write_service(source)
    result, note = "ok", "submitted through the API; submitted is not indexed"
    try:
        service.sitemaps().submit(siteUrl=prop, feedpath=outcome["target"]).execute()
    except Exception as exc:
        status = getattr(getattr(exc, "resp", None), "status", None)
        result, note = "failed", f"HTTP {status}" if status else type(exc).__name__
    return approvals.record(resolved, outcome["action"], outcome["target"], result,
                            approval_id=outcome["decision"]["approval_id"], run_date=run_date,
                            note=note, at=timestamp(today),
                            owner_said=outcome["decision"].get("owner_said"))
