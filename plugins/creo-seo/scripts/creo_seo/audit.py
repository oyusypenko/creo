"""Run the script checks that fit a contract and keep their findings.

Rules enforced here: a catalog id is attached only when the entry's modules are
switched on; a disabled check is listed with its reason and never fails; every
applicable entry that no script runs is listed with why.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from . import catalog, checks, live, market, runstore
from .checks.parity import CAVEAT
from .checks.stage import closed_state, domain_move, moved_pairs, read_map
from .commands import site as site_cmd
from .fetch import FetchRefused
from .htmlmeta import extract

HINTS = {"CNT-06": "run: site freshness GLOB", "IDX-04": "partly: site crawl",
         "PRC-05": "see the pipeline configuration",
         "LCH-02": "run: audit domain-move --old ORIGIN"}


class AuditError(ValueError):
    """The audit cannot run as asked (exit code 2)."""


def make_context(resolved, *, base: str | None = None, local: bool = False, today=None,
                 family: str | None = None, sample: int = 10, max_pages: int = 100,
                 extra_hosts: tuple[str, ...] = ()) -> checks.Context:
    contract = resolved.contract
    if local:
        base = base or contract.repo.get("commands", {}).get("local_url")
        if not base:
            raise AuditError("--local needs repo.commands.local_url in the contract")
    view = site_cmd._view(contract, base)
    if view.base and not view.local:
        raise AuditError(f"{view.base} is neither repo.commands.local_url nor a contract host")
    if family and family not in {f.id for f in contract.families}:
        raise AuditError(f"unknown family {family!r}")
    if extra_hosts:
        view.policy.allowed_hosts |= frozenset(extra_hosts)
    return checks.Context(resolved, view, today=today or datetime.now(timezone.utc).date(),
                          family=family, sample=sample, max_pages=max_pages)


def _attach(context: checks.Context, findings: list[dict]) -> tuple[list[dict], list[dict]]:
    """Drop ids of switched-off modules; split off disabled checks."""
    contract = context.contract
    modules = {e.id: set(e.modules) for e in catalog.load()[0]}
    kept, disabled, seen = [], [], set()
    for row in findings:
        key = (row["id"], row["catalog_id"])
        if key in seen:
            continue
        seen.add(key)
        entry = row["catalog_id"]
        if entry and not modules.get(entry, set()) <= contract.modules:
            row = {**row, "catalog_id": None}
        reason = contract.disabled_checks.get(entry)
        if reason:
            disabled.append({**row, "status": "info", "disabled_reason": reason})
        else:
            kept.append(row)
    order = {level: index for index, level in enumerate(checks.LEVELS)}
    kept.sort(key=lambda r: (r["family"] or "", order[r["level"]], r["id"]))
    return kept, disabled


def _not_run(context: checks.Context, ran: set[str]) -> list[dict]:
    registered = checks.registry()
    out = []
    for row in catalog.applicable(context.resolved):
        if row["check_kind"] == "script" and row["id"] in ran:
            continue
        if row["check_kind"] == "port":
            why = "port needed"
        elif row["check_kind"] == "manual":
            why = "manual"
        elif row["id"] in market.CHECKS.values():
            why = "run by market check"
        else:
            why = "no script yet" if row["id"] not in registered else "not selected"
        if row["mark"].startswith("needs"):
            why += f" ({row['mark']})"
        covered = [c.name for c in registered.get(row["id"], []) if row["id"] in ran]
        if covered:
            why += f"; partly covered by {', '.join(covered)}"
        elif row["id"] in HINTS:
            why += f"; {HINTS[row['id']]}"
        out.append({"id": row["id"], "title": row["title"], "reason": why})
    return out


def run_checks(context: checks.Context, only: set[str] | None = None) -> dict:
    """Run every registered check that fits; ``only`` narrows to ids or names."""
    contract = context.contract
    findings: list[dict] = []
    ran_checks, ran_ids = [], set()
    available = checks.discover()
    if only:
        known = {c.name for c in available} | {i for c in available for i in c.ids}
        if only - known:
            raise AuditError(f"no script check for: {', '.join(sorted(only - known))}")
    for item in available:
        # A disabled check still runs: its findings are listed with the reason.
        ids = set(item.ids)
        if only and not (only & (ids | {item.name})):
            continue
        if not item.runs_on(contract):
            if only:  # asked for by name: say so instead of passing silently
                findings.append(checks.finding(
                    item.name, "warn", f"{item.name} does not apply to this contract's stage "
                    "or modules", state="unavailable"))
            continue
        rows = item.func(context)
        if only and item.name not in only:
            # An unread edge stays: selecting its id must never turn it into a pass.
            rows = [r for r in rows if r["catalog_id"] in only
                    or (item.name == "edge" and r["state"] == "not_read")]
        findings += rows
        ran_checks.append(item.name)
        ran_ids |= ids - set(contract.disabled_checks)
    findings, disabled = _attach(context, findings)
    return {"generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "base": context.view.base or context.view.public_origin,
            "family": context.only_family, "checks_run": ran_checks, "findings": findings,
            "disabled": disabled, "not_run": _not_run(context, ran_ids),
            "only": sorted(only) if only else None,
            "caveats": [CAVEAT] if "parity" in ran_checks else []}


def save(context: checks.Context, document: dict) -> Path:
    """One file per family, so that parallel runs do not overwrite each other.

    The edge check also has its own file, which the baseline reads; a run of
    that check alone writes only it, so it never replaces the full audit. A run
    narrowed to some catalog ids is partial and leaves that file alone.
    """
    run_date = context.today.isoformat()
    name = f"audit.{context.only_family}" if context.only_family else "audit"
    only = document.get("only")
    if "edge" in document["checks_run"] and (only is None or "edge" in only):
        own = {**document, "family": None, "checks_run": ["edge"],
               **{key: [r for r in document[key] if r["id"].startswith("edge:")]
                  for key in ("findings", "disabled")}}
        path = runstore.save_json(context.contract, run_date, "checks/edge.json", own)
        if document["checks_run"] == ["edge"]:
            return path
    return runstore.save_json(context.contract, run_date, f"checks/{name}.json", document)


def unique(findings: list[dict]) -> list[dict]:
    """The same id with the same evidence is one finding."""
    seen: dict[tuple, dict] = {}
    for row in findings:
        seen.setdefault((row.get("id"), row.get("evidence")), row)
    return list(seen.values())


def merge(contract, run_date: str) -> dict:
    """Join the run's ``checks/audit.<family>.json`` into ``checks/audit.json``."""
    folder = runstore.run_dir(contract, run_date) / "checks"
    names = sorted(p.name for p in folder.glob("audit.*.json"))
    if not names:
        raise AuditError(f"no checks/audit.<family>.json in the run of {run_date}")
    parts = [runstore.load_json(contract, run_date, f"checks/{n}") for n in names]
    ran = sorted({c for p in parts for c in p["checks_run"]})
    missed = [{r["id"] for r in p["not_run"]} for p in parts]
    never = set.intersection(*missed)
    not_run = {r["id"]: r for p in parts for r in p["not_run"] if r["id"] in never}
    order = {level: index for index, level in enumerate(checks.LEVELS)}
    findings = unique([f for p in parts for f in p["findings"]])
    findings.sort(key=lambda r: (r["family"] or "", order[r["level"]], r["id"]))
    document = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "base": parts[0]["base"], "family": None, "merged": [f"checks/{n}" for n in names],
        "checks_run": ran, "findings": findings,
        "disabled": unique([f for p in parts for f in p["disabled"]]),
        "not_run": list(not_run.values()),
        "caveats": list(dict.fromkeys(c for p in parts for c in p["caveats"]))}
    path = runstore.save_json(contract, run_date, "checks/audit.json", document)
    return {**document, "written": str(path)}


def run_closed_state(context: checks.Context) -> list[dict]:
    """The fail-closed test, whatever stage the contract names."""
    return _attach(context, closed_state(context))[0]


def run_domain_move(context: checks.Context, old: str, map_file: str | None) -> list[dict]:
    old = old.rstrip("/")
    if live.canonical_form(old) == live.canonical_form(context.view.public_origin):
        raise AuditError("--old is the site itself")
    if map_file:
        try:
            pairs = read_map(Path(map_file).read_text(encoding="utf-8"), old,
                             context.view.public_origin)
        except OSError as exc:
            raise AuditError(f"cannot read {map_file}: {exc.strerror}") from None
        except ValueError as exc:
            raise AuditError(str(exc)) from None
    else:
        pairs = moved_pairs(context, old)
    return _attach(context, domain_move(context, old, pairs))[0]


def compare_rendered(context: checks.Context, url: str, rendered_file: str) -> tuple[dict, list[dict]]:
    """Facts of the fetched HTML against a rendered copy saved from a browser."""
    try:
        html = Path(rendered_file).read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise AuditError(f"cannot read {rendered_file}: {exc.strerror}") from None
    raw = context.page(url)
    if not raw.read:
        raise FetchRefused(raw.facts["reason"], f"{url} was not read: {raw.facts['reason']}")
    rendered = extract(html, url)
    text = checks.main_text(html)
    pairs = {
        "title": (raw.facts.get("title"), rendered.title),
        "canonical": (raw.facts.get("canonical"), rendered.canonical),
        "robots": (raw.facts.get("robots_meta"), rendered.robots_meta),
        "h1": (raw.facts.get("h1"), rendered.h1),
        "structured_data_types": (raw.facts.get("jsonld_types"), sorted(rendered.jsonld_types)),
        "main_text_words": (raw.words, len(text.split())),
        "links": (len(raw.facts.get("links", [])), len(rendered.links)),
    }
    findings = []

    def add(level, message):
        findings.append(checks.finding(
            "rendered", level, message, url=url, catalog="CRW-06",
            family=context.family_of(url), evidence=f"{url} against {rendered_file}"))

    for name in ("title", "canonical", "robots", "h1"):
        before, after = pairs[name]
        if after and not before:
            add("fail", f"{name} exists only after rendering: {after!r}")
        elif before != after:
            add("warn", f"{name} changes on rendering: {before!r} -> {after!r}")
    only = set(pairs["structured_data_types"][1]) - set(pairs["structured_data_types"][0] or [])
    if only:
        add("fail", f"structured data only after rendering: {', '.join(sorted(only))}")
    served = set(raw.text.splitlines())
    added = sum(len(line.split()) for line in text.splitlines() if line not in served)
    total = len(text.split())
    if total and added:
        level = "fail" if added > total / 2 else "info"
        add(level, f"{added} of {total} words of main text appear only after rendering")
    if pairs["links"][1] > pairs["links"][0]:
        add("warn", f"{pairs['links'][1] - pairs['links'][0]} more links after rendering")
    facts = {name: {"served": a, "rendered": b} for name, (a, b) in pairs.items()}
    return facts, _attach(context, findings)[0]
