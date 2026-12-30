"""Page families: counts, a stable sample per family and sampled index coverage.

Rules enforced here:

* A count comes from the ``family_counts`` adapter (measured) or from the
  sitemaps (estimated). A sitemap that could not be read in full gives
  ``not_read``, never a smaller number.
* URLs that match no family are reported, never dropped silently.
* The sample of a family keeps its members while they stay listed; vacancies
  are filled in the order of a hash of the URL.
* Coverage also counts the inspected URLs whose engine-selected canonical
  differs from the declared one.
* Coverage is a share of a sample with its size and a Wilson 95 percent
  interval. A change between two runs is named only when the intervals do not
  overlap.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field
from datetime import date, timedelta

from . import envelope, live, runstore, sitemaps
from .collectors import BadInput, Unavailable, validate_reading
from .contract import Contract
from .crawl import read_robots
from .fetch import FetchError, FetchRefused
from .weekly import _listed

PORT = "family_counts"
SAMPLES_FILE = "family-samples.json"
DEFAULT_SAMPLE = 20  # as the url_inspection collector
CAVEAT_SITEMAPS = "counted from sitemaps only"
NO_CHANGE = "no change shown"
_SITEMAP_BYTES = 50 * 1024 * 1024
_Z = 1.959964  # two-sided 95 percent


def family_of(contract: Contract, family_id: str):
    """The declared family, or BadInput naming the declared ids."""
    for family in contract.families:
        if family.id == family_id:
            return family
    known = ", ".join(f.id for f in contract.families) or "none"
    raise BadInput(f"unknown family {family_id!r} (declared: {known})")


# -- sitemap listing ---------------------------------------------------------

@dataclass
class Listing:
    """What the sitemaps list, under the public names of the site."""

    urls: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    foreign: list[str] = field(default_factory=list)
    truncated: bool = False

    @property
    def complete(self) -> bool:
        return bool(self.urls) and not self.errors and not self.truncated

    @property
    def problem(self) -> str:
        if self.errors:
            return f"sitemap not read: {self.errors[0]}"
        if self.truncated:
            return "the sitemap read stopped at a cap"
        return "the sitemaps list no URL of the site"


def view_of(contract: Contract, base: str | None) -> live.View:
    try:
        return live.View(contract, base)
    except FetchRefused as exc:
        raise Unavailable(f"nothing may be fetched: {exc}") from None


def listing(contract: Contract, base: str | None = None) -> Listing:
    """Every URL of the sitemaps named by robots.txt, else /sitemap.xml."""
    view = view_of(contract, base)

    def fetcher(url: str) -> bytes:
        try:
            response, _ = live.get(url, view, max_bytes=_SITEMAP_BYTES)
        except (FetchRefused, FetchError) as exc:
            raise sitemaps.SitemapFetchError(str(exc)) from None
        if response.status != 200:
            raise sitemaps.SitemapFetchError(f"HTTP {response.status}", response.status)
        return response.body

    robots, _ = read_robots(view)
    roots = [view.to_public(u) for u in robots.sitemaps] or [view.public_origin + "/sitemap.xml"]
    out, seen = Listing(), set()
    for root in roots:
        part = sitemaps.read(root, fetcher, max_urls=500_000)
        out.errors += [f"{c.url}: {c.error}" for c in part.children if c.error]
        out.truncated |= part.truncated
        for entry in part.urls:
            if entry.loc in seen:
                continue
            seen.add(entry.loc)
            (out.urls if view.is_site(entry.loc) else out.foreign).append(entry.loc)
    return out


def group(contract: Contract, urls: list[str]) -> tuple[dict[str, list[str]], list[str]]:
    """({family id: URLs}, URLs that match no family)."""
    found: dict[str, list[str]] = {f.id: [] for f in contract.families}
    other = []
    for url in urls:
        family = contract.family_for(url)
        (found[family.id] if family else other).append(url)
    return found, other


# -- counts ------------------------------------------------------------------

def counts(resolved, *, today: str, base: str | None = None) -> dict:
    """The family_counts reading, with ``summary`` holding listed.<family>.

    The result also carries ``unmatched`` (URLs or adapter families the contract
    does not know); :func:`save_counts` does not store that key.
    """
    contract = resolved.contract
    end = date.fromisoformat(today) - timedelta(days=1)
    window = {"from": (end - timedelta(days=6)).isoformat(), "to": end.isoformat()}
    command = contract.adapter(PORT)
    if command:
        return _adapter_counts(contract, command, window)
    return _sitemap_counts(contract, listing(contract, base), window)


def _adapter_counts(contract: Contract, command: str, window: dict) -> dict:
    try:
        env = envelope.run_adapter(command, PORT, ["--from", window["from"], "--to", window["to"]],
                                   cwd=contract.root)
    except envelope.AdapterError as exc:
        env = envelope.make(PORT, [], status="unavailable", reason=str(exc),
                            source=f"adapters.{PORT}", access="command", window=window)
    if env["status"] == "unavailable":
        reason = env.get("reason") or "the adapter gave no answer"
        env["summary"] = {f"listed.{f.id}": envelope.value(None, "not_read", reason=reason)
                          for f in contract.families}
        env["unmatched"] = []
        return env
    env["summary"] = _listed(contract, env["rows"])
    known = {f.id for f in contract.families}
    env["unmatched"] = sorted({r["family"] for r in env["rows"]} - known)
    if env["unmatched"]:
        env["caveats"] = list(env.get("caveats") or []) + [
            f"families not in the contract: {', '.join(env['unmatched'])}"]
    return env


def _sitemap_counts(contract: Contract, found: Listing, window: dict) -> dict:
    grouped, other = group(contract, found.urls)
    caveats = [CAVEAT_SITEMAPS]
    if other:
        caveats.append(f"{len(other)} listed URLs match no family pattern, for example {other[0]}")
    if found.foreign:
        caveats.append(f"{len(found.foreign)} listed URLs are on a host outside the contract")
    rows, summary = [], {}
    for family, urls in grouped.items():
        number = len(urls) if found.complete else None
        rows.append({"family": family, "locale": None, "listed": number,
                     "intended_index": None, "intended_noindex": None})
        summary[f"listed.{family}"] = (
            envelope.value(number, "estimated", reason=CAVEAT_SITEMAPS) if found.complete
            else envelope.value(None, "not_read", reason=found.problem))
    if not found.complete:
        caveats.append(found.problem)
    env = envelope.make(PORT, rows, status="ok" if found.complete else "partial",
                        source="sitemaps", access="http", window=window, caveats=caveats,
                        summary=summary)
    env["unmatched"] = other
    return env


def _has_number(env: dict) -> bool:
    return any(r.get("value") is not None for r in (env.get("summary") or {}).values())


def save_counts(contract: Contract, run_date: str, env: dict) -> str | None:
    """Store the reading; a failed read never replaces one that holds numbers."""
    stored = runstore.load_reading(contract, run_date, PORT)
    if stored is not None and _has_number(stored) and not _has_number(env):
        return None
    kept = {k: v for k, v in env.items() if k != "unmatched"}
    return str(runstore.save_reading(contract, run_date, PORT, kept, replace=True))


# -- sample ------------------------------------------------------------------

def _order(url: str) -> str:
    return hashlib.sha256(url.encode("utf-8")).hexdigest()


def _samples_path(contract: Contract):
    return runstore.runs_dir(contract) / SAMPLES_FILE


def stored_samples(contract: Contract) -> dict[str, list[str]]:
    path = _samples_path(contract)
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return {str(k): [str(u) for u in v] for k, v in data.items()}
    except (ValueError, AttributeError, TypeError):
        raise BadInput(f"{path} is not a map of family to URL list") from None


def default_size(contract: Contract) -> int:
    return (contract.source("url_inspection") or {}).get("sample_per_family") or DEFAULT_SAMPLE


def sample(resolved, family: str, n: int | None = None, *, base: str | None = None,
           save: bool = True, listed: Listing | None = None) -> dict:
    """{"family", "urls", "listed", "complete", "note"} for one family.

    Members stay while the sitemaps list them. When the sitemaps could not be
    read in full, no member is removed and nothing is stored.
    """
    contract = resolved.contract
    family_of(contract, family)
    n = n if n is not None else default_size(contract)
    if n < 1:
        raise BadInput("the sample size must be 1 or more")
    found = listed or listing(contract, base)
    urls = set(group(contract, found.urls)[0][family])
    stored = stored_samples(contract)
    previous = stored.get(family, [])
    kept = [u for u in previous if u in urls or not found.complete]
    fresh = sorted(urls - set(kept), key=_order)
    members = kept + fresh[:max(n - len(kept), 0)]
    if not members:
        reason = found.problem if not found.complete else "no sitemap URL"
        raise Unavailable(f"no URL to sample for family {family}: {reason}")
    if save and found.complete and members != previous:
        text = json.dumps({**stored, family: members}, indent=2) + "\n"
        runstore.write_atomic(_samples_path(contract), text.encode("utf-8"))
    return {"family": family, "urls": sorted(members[:n], key=_order), "listed": len(urls),
            "complete": found.complete, "note": None if found.complete else found.problem}


# -- coverage ----------------------------------------------------------------

def wilson(hits: int, n: int) -> tuple[float, float]:
    """Wilson score interval, 95 percent."""
    share = hits / n
    denominator = 1 + _Z * _Z / n
    centre = share + _Z * _Z / (2 * n)
    spread = _Z * math.sqrt(share * (1 - share) / n + _Z * _Z / (4 * n * n))
    return (max((centre - spread) / denominator, 0.0),
            min((centre + spread) / denominator, 1.0))


def inspected(contract: Contract, env: dict) -> dict[str, dict[str, bool | None]]:
    """{family: {url: indexed or None}} from a url_inspection reading."""
    out: dict[str, dict[str, bool | None]] = {}
    for row in env.get("rows") or []:
        url = row.get("url")
        family = row.get("family") or getattr(contract.family_for(url or ""), "id", None)
        if url and family:
            indexed = row.get("indexed")
            out.setdefault(family, {})[url] = indexed if isinstance(indexed, bool) else None
    return out


def _measure(urls: dict[str, bool | None]) -> dict | None:
    answered = [v for v in urls.values() if v is not None]
    if not answered:
        return None
    hits, n = sum(answered), len(answered)
    low, high = wilson(hits, n)
    return {"n": n, "indexed": hits, "share": round(hits / n, 4),
            "low": round(low, 4), "high": round(high, 4), "unanswered": len(urls) - n}


def _compare(now: dict, before: dict | None) -> str:
    if before is None:
        return "no earlier reading"
    if now["low"] > before["high"]:
        return "up"
    if now["high"] < before["low"]:
        return "down"
    return NO_CHANGE


def _earlier_reading(contract: Contract, run_date: str) -> tuple[str | None, dict | None]:
    day = runstore.previous_run(contract, run_date)
    while day:
        env = runstore.load_reading(contract, day, "url_inspection")
        if env is not None and env.get("rows"):
            return day, env
        day = runstore.previous_run(contract, day)
    return None, None


def canonical_differences(contract: Contract, env: dict) -> dict[str, tuple[int, int]]:
    """{family: (URLs whose engine canonical differs from the declared one, URLs with both)}."""
    out: dict[str, tuple[int, int]] = {}
    for row in env.get("rows") or []:
        chosen, declared_one = row.get("google_canonical"), row.get("user_canonical")
        family = row.get("family") or getattr(contract.family_for(row.get("url") or ""), "id", None)
        if not (chosen and declared_one and family):
            continue
        differs, both = out.get(family, (0, 0))
        differs += live.canonical_form(chosen) != live.canonical_form(declared_one)
        out[family] = (differs, both + 1)
    return out


def rich_results(contract: Contract, env: dict) -> dict[str, tuple[int, int]]:
    """{family: (URLs with an invalid rich-results verdict, URLs with a verdict)}.

    "FAIL" is the API's invalid verdict; a URL without rich results is not counted.
    """
    out: dict[str, tuple[int, int]] = {}
    for row in env.get("rows") or []:
        verdict = row.get("rich_results_verdict")
        family = row.get("family") or getattr(contract.family_for(row.get("url") or ""), "id", None)
        if not family or verdict in (None, "VERDICT_UNSPECIFIED"):
            continue
        invalid, checked = out.get(family, (0, 0))
        out[family] = (invalid + (verdict == "FAIL"), checked + 1)
    return out


def coverage(resolved, run_date: str, *, save: bool = True) -> dict:
    """Indexed share per family from this run's url_inspection reading.

    Adds any missing ``indexed_sample.<family>`` to that reading's summary.
    """
    contract = resolved.contract
    env = runstore.load_reading(contract, run_date, "url_inspection")
    before_date, before = _earlier_reading(contract, run_date)
    source = contract.source("url_inspection")
    declared = source is not None and source.get("access") != "none"
    now = inspected(contract, env or {})
    past = inspected(contract, before or {})
    where = (str(runstore.run_dir(contract, run_date) / "readings" / "url_inspection.json")
             if env else None)
    families, findings, summary = [], [], {}
    canonicals = canonical_differences(contract, env or {})
    rich = rich_results(contract, env or {})
    for family in contract.families:
        current = _measure(now.get(family.id, {}))
        row = {"family": family.id, "listed_column": f"indexed_sample.{family.id}"}
        if current is None:
            state = "not_read" if declared or env else "unavailable"
            reason = (((env or {}).get("reason") or "no URL of the family was answered") if env
                      else "no url_inspection reading this run" if declared
                      else "sources.url_inspection is not declared")
            families.append({**row, "state": state, "reason": reason})
            summary[row["listed_column"]] = envelope.value(None, state, reason=reason)
            continue
        earlier = _measure(past.get(family.id, {}))
        comparison = _compare(current, earlier)
        common = len(set(now.get(family.id, {})) & set(past.get(family.id, {})))
        row.update(current, state="sampled", comparison=comparison, previous=earlier,
                   previous_run=before_date if earlier else None, common_urls=common)
        differs, both = canonicals.get(family.id, (0, 0))
        row.update(canonical_differs=differs if both else None, canonical_compared=both)
        if differs:
            findings.append({
                "id": "coverage.canonical_differs", "catalog_id": "IDX-02", "level": "warn",
                "family": family.id, "state": "sampled", "n": both, "evidence": where,
                "message": f"the engine-selected canonical differs from the declared one for "
                           f"{differs} of {both} inspected URLs"})
        invalid, checked = rich.get(family.id, (0, 0))
        row.update(rich_results_invalid=invalid if checked else None, rich_results_checked=checked)
        if invalid:
            findings.append({
                "id": "coverage.rich_results_invalid", "catalog_id": None, "level": "warn",
                "family": family.id, "state": "sampled", "n": checked, "evidence": where,
                "message": f"the rich-results verdict is invalid for {invalid} of {checked} "
                           "inspected URLs with a verdict"})
        families.append(row)
        summary[row["listed_column"]] = envelope.value(current["share"], "sampled", n=current["n"])
        if comparison == "down":
            findings.append({
                "id": "coverage.indexed_share_down", "catalog_id": "IDX-01", "level": "warn",
                "family": family.id, "state": "sampled", "n": current["n"], "evidence": where,
                "message": f"indexed share of the sample fell from {earlier['share']} "
                           f"(n={earlier['n']}, {before_date}) to {current['share']} "
                           f"(n={current['n']}); the intervals do not overlap"})
    if save and env is not None:
        _fill_summary(contract, run_date, env, summary)
    return {"run_date": run_date, "previous_run": before_date, "reading": where,
            "families": families, "findings": findings}


def _fill_summary(contract: Contract, run_date: str, env: dict, summary: dict) -> None:
    present = env.get("summary") or {}
    missing = {k: v for k, v in summary.items() if k not in present}
    if not missing:
        return
    updated = {**env, "summary": {**present, **missing}}
    if not validate_reading(updated):
        runstore.save_reading(contract, run_date, "url_inspection", updated, replace=True)
