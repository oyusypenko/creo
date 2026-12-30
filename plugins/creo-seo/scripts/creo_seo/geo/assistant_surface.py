"""The product's own surface for assistants (module ``assistant-surface``).

Checks: agreement between the published tool list, llms.txt and the public
pages; calls and errors; distinct accounts; sign-ups after a connection. The
listing state is read by the listing tracker. Only names are compared.
"""

from __future__ import annotations

import json
import re
from datetime import date, timedelta

from .. import runstore, sources
from ..collectors import BadInput, Unavailable, adapters, not_read, scrub
from . import GeoError, finding

CAPABILITY = "assistant_usage"
_NAME = re.compile(r"^[A-Za-z][\w.-]*$")


def tool_names(text: str) -> list[str]:
    """JSON (a list, or {"tools": [...]}, of names or {"name"}), else one name per line."""
    try:
        data = json.loads(text)
    except ValueError:
        data = [line.strip() for line in text.splitlines()
                if line.strip() and not line.startswith("#")]
    if isinstance(data, dict):
        data = data.get("tools", (data.get("result") or {}).get("tools"))
    names = []
    for item in data if isinstance(data, list) else []:
        name = item.get("name") if isinstance(item, dict) else item
        if isinstance(name, str) and _NAME.match(name.strip()):
            names.append(name.strip())
    if not names:
        raise GeoError("the tool list holds no tool name")
    return list(dict.fromkeys(names))


def _named_in(text: str, name: str) -> bool:
    return re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", text) is not None


def _candidates(text: str, names: list[str]) -> set[str]:
    """Code-marked words written like the listed names (same separators)."""
    separators = {c for name in names for c in name if c in "_-."}
    camel = any(re.search(r"[a-z][A-Z]", n) for n in names)
    marked = re.findall(r"`([^`\n]+)`", text) + re.findall(r"<code[^>]*>([^<]+)</code>", text)
    found = set()
    for word in (w.strip().removesuffix("()") for w in marked):
        if _NAME.match(word) and (any(s in word for s in separators)
                                  or camel and re.search(r"[a-z][A-Z]", word)):
            if not re.search(r"\.(txt|md|json|html?|xml|com|org)$", word, re.I):
                found.add(word)
    return found


def agreement(names: list[str], documents: dict[str, str | None], tools_source: str) -> dict:
    """``documents`` maps "llms.txt" and "pages" to their text, None when not read."""
    out, findings = {}, []
    for label, text in documents.items():
        if text is None:
            out[label] = {"state": "not_read", "missing": None, "unlisted": None}
            continue
        missing = [n for n in names if not _named_in(text, n)]
        unlisted = sorted(_candidates(text, names) - set(names))
        out[label] = {"state": "measured", "missing": missing, "unlisted": unlisted}
        if missing:
            findings.append(finding("surface.tool_missing", "warn", f"in the tool list, not in "
                                    f"{label}: {', '.join(missing)}", f"{tools_source} and {label}",
                                    catalog_id="GEO-03"))
        if unlisted:
            findings.append(finding("surface.tool_unlisted", "warn", f"in {label}, not in the "
                                    f"tool list (by the way it is written): {', '.join(unlisted)}",
                                    f"{label} and {tools_source}", catalog_id="GEO-03"))
    return {"tools": names, "documents": out, "findings": findings}


def read_usage(resolved, run_date: str, today: str, *, save: bool = True) -> dict:
    """The run's assistant_usage reading; read now through the port when there is none."""
    contract = resolved.contract
    stored = runstore.load_reading(contract, run_date, CAPABILITY)
    if stored is not None and stored.get("status") != "unavailable":
        return stored
    end = date.fromisoformat(run_date) - timedelta(days=1)
    start = end - timedelta(days=6)
    try:
        if contract.source(CAPABILITY) is not None:
            env = sources.read(resolved, CAPABILITY, start=start, end=end, run_date=run_date,
                               today=today)
        else:
            env = adapters.run_command(resolved, CAPABILITY, start=start, end=end)
    except (Unavailable, BadInput) as exc:
        return {"status": "unavailable", "reason": str(exc), "rows": [], "summary": {
            c: not_read(str(exc)) for c in ("assistant_calls_7d", "assistant_error_share")}}
    env = scrub(env)
    if save:
        runstore.save_reading(contract, run_date, CAPABILITY, env, replace=True)
    return env


def _count(rows: list[dict], key: str, how=sum) -> dict:
    cells = [r.get(key) for r in rows]
    if not cells or any(not isinstance(c, (int, float)) for c in cells):
        return not_read(f"{key} is missing or suppressed" if rows else "no rows")
    return {"value": how(cells), "state": "measured"}


def usage(env: dict) -> dict:
    """Calls, errors, accounts and sign-ups of one reading, with their findings."""
    rows = env.get("rows") or []
    evidence = f"assistant_usage reading ({env.get('source') or env.get('reason')})"
    out = {key: _count(rows, key) for key in ("calls", "errors", "signups_after_connect")}
    accounts = _count(rows, "accounts", max)
    if accounts["state"] == "measured":
        accounts["note"] = ("the highest single day: distinct accounts over the window cannot be "
                            "added up from daily rows")
    out["accounts_peak_day"] = accounts
    out["summary"] = env.get("summary") or {}
    findings = []
    if env.get("status") == "unavailable":
        findings.append(finding("surface.usage_not_read", "warn", f"usage not read: "
                                f"{env.get('reason')}", evidence, state="not_read",
                                catalog_id="GEO-03"))
    else:
        if accounts["state"] != "measured" and out["calls"]["value"]:
            findings.append(finding("surface.no_accounts", "warn", "calls cannot be tied to "
                                    "accounts", evidence, state="not_read", catalog_id="GEO-03"))
        if out["signups_after_connect"]["state"] != "measured":
            findings.append(finding("surface.no_signup_link", "warn", "sign-ups after a "
                                    "connection are not recorded", evidence, state="not_read",
                                    catalog_id="GEO-03"))
    out["findings"] = findings
    return out
