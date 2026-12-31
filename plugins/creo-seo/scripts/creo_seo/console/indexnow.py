"""IndexNow: tell participating engines which URLs changed.

Rules enforced here: only URLs on contract hosts that are among the changed
URLs are sent; each needs an allowing approval decision, and a batch that would
pass an approval's count limit is not sent at all; the key comes from the
environment variable the contract names and must be served by the site before
anything is sent; 200 and 202 mean "received", never "indexed".
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urlsplit

from .. import approvals, credentials, ledgers, live, readonly
from ..collectors import Unavailable
from ..fetch import FetchError, FetchPolicy, FetchRefused, fetch
from . import actions, preconditions

ACTION = "indexnow.ping"
ENDPOINT = "https://api.indexnow.org/indexnow"
ENDPOINT_HOST = "api.indexnow.org"
BATCH = 10_000  # reference/search-engine-rules.md
_KEY = re.compile(r"^[A-Za-z0-9-]{8,128}$")  # the protocol's key format


def settings(contract) -> tuple[str, str | None]:
    """(key, key location or None) from [sources.indexnow]."""
    source = contract.data.get("sources", {}).get("indexnow") or {}
    if source.get("access") == "none":
        raise Unavailable("sources.indexnow is declared absent")
    name = source.get("key_env")
    if not name:
        raise Unavailable("sources.indexnow.key_env is not declared in the contract")
    key = credentials.get(name)
    if not key:
        raise Unavailable(f"credential {name} is not set")
    if not _KEY.match(key):
        raise Unavailable(f"the value of {name} is not an IndexNow key (8 to 128 letters, "
                          "digits or dashes)")
    return key, source.get("key_location")


def key_url(contract, host: str, key: str, location: str | None) -> str:
    """The declared key location when it is on this host, else /<key>.txt."""
    if location and (urlsplit(location).hostname or "").lower() == host:
        return location
    scheme = urlsplit(contract.url).scheme or "https"
    return f"{scheme}://{host}/{key}.txt"


def check_key(contract, host: str) -> dict:
    """Is the key file served by ``host`` and does it hold the key?"""
    key, location = settings(contract)
    url = key_url(contract, host, key, location)
    view = live.View(contract)
    if not view.is_site(url):
        ok, message, state = False, f"{host} is not a contract host", "not_read"
    else:
        try:
            response = fetch(url, view.policy, follow=False)
        except (FetchRefused, FetchError) as exc:
            ok, message, state = False, f"key file not read: {exc}", "not_read"
        else:
            state = "measured"
            ok = response.status == 200 and response.text().strip() == key
            message = ("key file found" if ok else
                       f"key file answers {response.status}" if response.status != 200 else
                       "the key file does not hold the key")
    return preconditions.finding("indexnow_key", ok, _hide(message, key), _hide(url, key),
                                 state=state)


def _hide(text: str, key: str) -> str:
    return credentials.redact(text).replace(key, credentials.REDACTED)


def _over_limit(decisions: list, count: int) -> str | None:
    """An approval's count limit must hold for the whole batch, not per URL."""
    for decision in decisions:
        for name, numbers in (decision.cap or {}).items():
            if name.startswith("approval_") and numbers["used"] + count > numbers["limit"]:
                left = numbers["limit"] - numbers["used"]
                return (f"{count} URLs but the approval leaves {left} "
                        f"({name.removeprefix('approval_').replace('_', ' ')})")
    return None


def _post(policy: FetchPolicy, body: dict) -> tuple[str, str]:
    """(result, note) of one request."""
    try:
        response = fetch(ENDPOINT, policy, method="POST",
                         data=json.dumps(body).encode("utf-8"),
                         content_type="application/json; charset=utf-8")
    except (FetchRefused, FetchError) as exc:
        return "failed", f"no answer: {exc}"
    if response.status == 200:
        return "received", "HTTP 200: received, not verified or indexed"
    if response.status == 202:
        return "received", "HTTP 202: received, key validation pending"
    return "failed", f"HTTP {response.status}"


def ping(resolved, urls: list[str], *, today: str, run_date: str | None = None,
         since: str | None = None, changed_file: Path | None = None,
         owner_said: str | None = None) -> dict:
    """Send the allowed URLs. ``code``: 0 all received, 1 refused or failed, 4 no approval."""
    contract = resolved.contract
    urls = list(dict.fromkeys(preconditions.absolute(contract, u) for u in urls if u.strip()))
    if not urls:
        raise ValueError("no URL given: pass --url or --urls")
    out = {"action": ACTION, "urls": urls, "preconditions": [], "sent": [], "refused": [],
           "code": 1, "reason": ""}
    not_now = readonly.action_reason(resolved, ACTION, today)
    if not_now:
        out.update(reason=not_now, refused=[{"url": u, "reason": not_now} for u in urls])
        return out
    ctx = preconditions.Context(resolved, ACTION, "", today, since=since,
                                changed_file=changed_file)
    try:
        out["preconditions"] = preconditions.indexnow_checks(ctx, urls)
    except preconditions.SourceUnavailable as exc:
        raise Unavailable(str(exc)) from None
    if not preconditions.passed(out["preconditions"]):
        out["reason"] = "preconditions not met; nothing was sent"
        out["refused"] = [{"url": f["evidence"].split(" ")[0], "reason": f["message"]}
                          for f in out["preconditions"] if f["level"] == "fail"]
        return out
    decisions = {u: approvals.decide_with_session(
        resolved, ACTION, u, today=today, run_date=run_date, owner_said=owner_said)
        for u in urls}
    out["refused"] = [{"url": u, "reason": d.reason} for u, d in decisions.items()
                      if not d.allowed]
    if any(d.code == 4 for d in decisions.values()):
        out.update(code=4, reason="needs the owner's approval; nothing was sent")
        return out
    allowed = {u: d for u, d in decisions.items() if d.allowed}
    if not allowed:
        out["reason"] = "every URL is refused; nothing was sent"
        return out
    over = _over_limit(list(allowed.values()), len(allowed))
    if over:
        out["reason"] = f"{over}; nothing was sent"
        out["refused"] += [{"url": u, "reason": over} for u in allowed]
        return out
    return _send(resolved, out, allowed, today=today, run_date=run_date)


def _send(resolved, out: dict, allowed: dict, *, today: str, run_date: str | None) -> dict:
    contract = resolved.contract
    key, location = settings(contract)
    ledgers.path(contract, "console-actions")  # fail before sending, not after
    hosts: dict[str, list[str]] = {}
    for url in allowed:
        hosts.setdefault((urlsplit(url).hostname or "").lower(), []).append(url)
    keys = [check_key(contract, host) for host in hosts]
    out["preconditions"] += keys
    if not preconditions.passed(keys):
        out["reason"] = "the key file check failed; nothing was sent"
        return out
    policy = FetchPolicy.from_contract(contract, extra_hosts=[ENDPOINT_HOST])
    for host, group in hosts.items():
        for start in range(0, len(group), BATCH):
            batch = group[start:start + BATCH]
            body = {"host": host, "key": key, "urlList": batch,
                    "keyLocation": key_url(contract, host, key, location)}
            result, note = _post(policy, body)
            note = _hide(note, key)
            for url in batch:
                approvals.record(resolved, ACTION, url, result,
                                 approval_id=allowed[url].approval_id, run_date=run_date,
                                 note=note, at=actions.timestamp(today),
                                 owner_said=allowed[url].owner_said)
                out["sent"].append({"url": url, "result": result, "note": note})
    failed = [s for s in out["sent"] if s["result"] != "received"]
    out["code"] = 1 if failed or out["refused"] else 0
    out["reason"] = (f"{len(out['sent']) - len(failed)} received, {len(failed)} failed, "
                     f"{len(out['refused'])} refused")
    return out
