"""Staged rollout of a template change, and the guard on removals.

Rules enforced here:

* The first batch is at most ``template_batch_first``; later batches are at most
  ``template_batch_next``, one a week.
* The next batch is refused when the indexed share of the shipped batch is below
  ``template_stop_below_indexed`` or was not read. A URL whose inspection gave
  no answer counts against the batch, never for it.
* A URL with a click (or an AI citation) inside ``noindex_lookback_days`` is
  protected from noindex and redirect. When the stored search readings do not
  cover that window, every URL is protected.
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from urllib.parse import urljoin

from . import families, live, market_uses, runstore
from .collectors import BadInput, parse_day

PLAN_FILE = "rollout.json"
# A run is weekly, so readings may end this many days before today.
MAX_END_LAG = 7
SEARCH_SOURCES = ("search_performance", "bing_performance")
# reading -> the field that proves a URL was used
USE_FIELDS = {"search_performance": "clicks", "bing_performance": "clicks",
              "search_ai_performance": "clicks", "bing_ai_performance": "citations"}


# -- staged rollout ----------------------------------------------------------

def _plans(contract) -> dict:
    path = runstore.runs_dir(contract) / PLAN_FILE
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return dict(data)
    except (ValueError, TypeError):
        raise BadInput(f"{path} is not a JSON object") from None


def _save_plan(contract, family: str, entry: dict) -> None:
    text = json.dumps({**_plans(contract), family: entry}, indent=2) + "\n"
    runstore.write_atomic(runstore.runs_dir(contract) / PLAN_FILE, text.encode("utf-8"))


def plan(resolved, family: str, total: int, *, today: str) -> dict:
    """Batches of ``total`` URLs, one a week, stored for ``next_batch``."""
    contract = resolved.contract
    families.family_of(contract, family)
    if total < 1:
        raise BadInput("--total must be 1 or more")
    first, later = contract.policy("template_batch_first"), contract.policy("template_batch_next")
    if first < 1 or later < 1:
        raise BadInput("the batch sizes of [policy] must be 1 or more")
    sizes = [min(first, total)]
    while sum(sizes) < total:
        sizes.append(min(later, total - sum(sizes)))
    start = date.fromisoformat(today)
    batches = [{"batch": i + 1, "size": size,
                "earliest": (start + timedelta(weeks=i)).isoformat()}
               for i, size in enumerate(sizes)]
    # A new plan is a new change: the batch of an earlier one is forgotten.
    _save_plan(contract, family, {"total": total, "planned": today, "batches": batches})
    return {"family": family, "total": total,
            "stop_below_indexed": contract.policy("template_stop_below_indexed"),
            "batches": batches}


def _batch_reading(contract, run_date: str, variant: str | None) -> dict | None:
    return runstore.load_reading(contract, run_date, "url_inspection", variant)


def batch_coverage(contract, family: str, batch: list[str], env: dict | None) -> dict:
    """Indexed share of the batch URLs that the reading answered."""
    if env is None:
        return {"state": "not_read", "reason": "no url_inspection reading this run"}
    found = {live.canonical_form(u): v
             for u, v in families.inspected(contract, env).get(family, {}).items()}
    rows = [found[k] for k in {live.canonical_form(u) for u in batch} if k in found]
    answered = [v for v in rows if v is not None]
    if not answered:
        return {"state": "not_read",
                "reason": env.get("reason") or "no URL of the shipped batch was inspected"}
    hits, n = sum(answered), len(answered)
    low, high = families.wilson(hits, n)
    return {"state": "sampled", "n": n, "share": round(hits / n, 4), "low": round(low, 4),
            "high": round(high, 4), "unanswered": len(rows) - n,
            "floor": round(hits / len(rows), 4)}


def next_batch(resolved, family: str, *, today: str, run_date: str | None = None,
               urls: list[str] | None = None, variant: str | None = None,
               shipped_on: str | None = None) -> dict:
    """May the next batch ship? ``urls`` names the shipped batch and is remembered."""
    contract = resolved.contract
    families.family_of(contract, family)
    stored = _plans(contract).get(family, {})
    if urls:
        _save_plan(contract, family, {**stored, "shipped_urls": urls})
    batch = urls or stored.get("shipped_urls") or []
    threshold = contract.policy("template_stop_below_indexed")
    run_date = run_date or today
    env = _batch_reading(contract, run_date, variant)
    measured = (batch_coverage(contract, family, batch, env) if batch else
                {"state": "not_read", "reason": "the shipped batch is not named; pass --urls FILE"})
    reasons = []
    if measured["state"] == "not_read":
        reasons.append(f"the indexed share of the shipped batch is not_read: {measured['reason']}")
    elif measured["floor"] < threshold:
        unread = (f" with {measured['unanswered']} unanswered URLs counted as not indexed"
                  if measured["unanswered"] else "")
        reasons.append(f"indexed share {measured['floor']}{unread} is below {threshold}")
    if shipped_on:
        shipped = parse_day(shipped_on)
        if shipped is None:
            raise BadInput(f"not a date (YYYY-MM-DD): {shipped_on}")
        if (date.fromisoformat(today) - shipped).days < 7:
            reasons.append(f"the last batch shipped {shipped_on}: one batch a week")
    allowed = not reasons
    where = None
    if env is not None:
        name = f"url_inspection{'.' + variant if variant else ''}.json"
        where = str(runstore.run_dir(contract, run_date) / "readings" / name)
    findings = [] if allowed else [{
        "id": "rollout.stop", "catalog_id": "IDX-09", "level": "fail", "family": family,
        "state": measured["state"], "evidence": where, "message": "; ".join(reasons)}]
    return {"family": family, "allowed": allowed,
            "next_batch_size": contract.policy("template_batch_next") if allowed else 0,
            "threshold": threshold, "coverage": measured, "batch_urls": len(batch),
            "reasons": reasons, "findings": findings}


# -- guarded removal ---------------------------------------------------------

def _readings(contract):
    """(run date, capability, envelope) of every stored search reading."""
    base = runstore.runs_dir(contract)
    if not base.is_dir():
        return
    for folder in sorted(base.iterdir()):
        try:
            day = runstore.check_date(folder.name)
        except runstore.RunStoreError:
            continue
        for name, env in runstore.list_readings(contract, day).items():
            capability = name.partition(".")[0]
            if capability in USE_FIELDS and name != f"{capability}.hourly":
                yield day, capability, env


def _window(env: dict) -> tuple[date | None, date | None]:
    span = env.get("window") or {}
    start, end = parse_day(span.get("from")), parse_day(span.get("to"))
    through = parse_day(env.get("data_through"))
    if end and through:
        end = min(end, through)
    return start, end or through


def _truncated(env: dict) -> bool:
    return any("truncated" in c for c in env.get("caveats") or [])


def _page_url(contract, row: dict) -> str | None:
    page = row.get("page")
    if not isinstance(page, str) or not page.strip():
        return None
    return live.canonical_form(urljoin(contract.url.rstrip("/") + "/", page.strip()))


def usage(contract, *, today: str, lookback: int) -> tuple[dict[str, dict], list[str]]:
    """({url: proof of use inside the window}, why the window is not covered)."""
    end = date.fromisoformat(today)
    first = end - timedelta(days=lookback)
    used: dict[str, dict] = {}
    covered: dict[str, set[date]] = {}
    for run_date, capability, env in _readings(contract):
        if env.get("status") == "unavailable":
            continue
        field = USE_FIELDS[capability]
        start, stop = _window(env)
        pages = 0
        for row in env.get("rows") or []:
            url = _page_url(contract, row)
            if url is None:
                continue
            pages += 1
            amount = row.get(field)
            day = parse_day(row.get("date")) or stop
            if isinstance(amount, (int, float)) and amount > 0 and (day is None or day >= first):
                used.setdefault(url, {
                    "source": capability, "field": field, "run_date": run_date,
                    "date": day.isoformat() if day else None})
        if pages and start and stop and not _truncated(env):
            covered.setdefault(capability, set()).update(
                start + timedelta(days=n) for n in range((stop - start).days + 1))
    return used, _gaps(contract, covered, first, end)


def _gaps(contract, covered: dict[str, set[date]], first: date, end: date) -> list[str]:
    declared = [c for c in SEARCH_SOURCES
                if (contract.source(c) or {}).get("access", "none") != "none"]
    if not declared:
        return ["no search-performance source is declared"]
    out = []
    for capability in declared:
        days = covered.get(capability, set())
        last = max(days, default=first)
        if last < end - timedelta(days=MAX_END_LAG):
            out.append(f"{capability}: no complete page reading ends in the last "
                       f"{MAX_END_LAG} days")
            continue
        missing = [n for n in range((last - first).days + 1)
                   if first + timedelta(days=n) not in days]
        if missing:
            out.append(f"{capability}: {len(missing)} days of the {(end - first).days}-day "
                       f"look-back have no complete page reading, first "
                       f"{(first + timedelta(days=missing[0])).isoformat()}")
    return out


def removal_check(resolved, urls: list[str], *, today: str, save: bool = True) -> dict:
    """Which of these URLs may not be noindexed or redirected."""
    contract = resolved.contract
    if not urls:
        raise BadInput("the URL file lists no URL")
    lookback = contract.policy("noindex_lookback_days")
    used, gaps = usage(contract, today=today, lookback=lookback)
    rows, per_family = [], {}
    for given in dict.fromkeys(urls):
        url = live.canonical_form(urljoin(contract.url.rstrip("/") + "/", given))
        family = getattr(contract.family_for(url), "id", None)
        proof = used.get(url)
        if proof:
            when = proof["date"] or "an undated row"
            reason = f"{proof['field']} in {proof['source']} on {when}"
        else:
            reason = f"look-back not covered: {gaps[0]}" if gaps else None
        row = {"url": url, "family": family, "protected": reason is not None, "reason": reason,
               "state": "measured" if proof else ("not_read" if gaps else "measured")}
        rows.append(row)
        count = per_family.setdefault(family or "(no family)", {"affected": 0, "protected": 0})
        count["affected"] += 1
        count["protected"] += row["protected"]
    value = market_uses.link_value(contract, today, [r["url"] for r in rows])
    worth = {p["url"]: p for p in value["pages"]}
    for row in rows:
        if row["url"] in worth:
            row["keep_or_redirect"] = market_uses.value_text(worth[row["url"]])
    findings = []
    for name, count in per_family.items():
        if count["protected"]:
            findings.append({
                "id": "removal.protected", "catalog_id": None, "level": "fail",
                "family": None if name == "(no family)" else name,
                "state": "not_read" if gaps else "measured",
                "evidence": str(runstore.run_dir(contract, today) / "checks" / "removal.json"),
                "message": f"{count['protected']} of {count['affected']} affected URLs are "
                           "protected"})
    result = {"lookback_days": lookback, "covered": not gaps, "gaps": gaps,
              "affected": len(rows), "protected": sum(r["protected"] for r in rows),
              "families": per_family, "urls": rows, "findings": findings,
              "link_value_checked": value["checked"]}
    if save:
        runstore.save_json(contract, today, "checks/removal.json", result)
    return result
