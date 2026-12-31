"""The two scorecards: search and GEO, kept apart.

Each is a list of checks with a state and counts. Nothing is weighted, added or
averaged into one number, and engines are reported one by one.
"""

from __future__ import annotations

import json
from pathlib import Path

from .. import run_record, runstore
from . import matrix, offsite, panel as panel_module

# Which crawler operator and which exposure reading belong to a panel engine id.
ENGINES_FILE = Path(__file__).resolve().parents[3] / "reference" / "geo" / "engines.json"


def engine_table() -> dict[str, tuple[str, str | None]]:
    """{engine id: (crawler operator, exposure capability or None)}, from the data file."""
    rows = json.loads(ENGINES_FILE.read_text(encoding="utf-8"))["engines"]
    return {r["id"]: (r["operator"], r["exposure"]) for r in rows}


def _check(check: str, title: str, *, state: str, result: str, counts: dict | None = None,
           values: dict | None = None, evidence: list[str] | None = None,
           reason: str | None = None) -> dict:
    out = {"id": check, "title": title, "state": state, "result": result,
           "counts": counts or {}, "values": values or {}, "evidence": evidence or []}
    if reason:
        out["reason"] = reason
    return out


def _result(findings: list[dict]) -> tuple[str, dict]:
    counts = {level: sum(f.get("level") == level for f in findings)
              for level in ("fail", "warn", "info")}
    return ("fail" if counts["fail"] else "warn" if counts["warn"] else "pass"), counts


class _Run:
    def __init__(self, contract, run_date: str) -> None:
        self.contract = contract
        self.folder = runstore.run_dir(contract, run_date)
        self.run_date = run_date
        self.readings = runstore.list_readings(contract, run_date)

    def checks_file(self, name: str) -> dict | None:
        return runstore.load_json(self.contract, self.run_date, f"checks/{name}.json")

    def from_checks(self, check: str, title: str, name: str, **values) -> dict:
        document = self.checks_file(name)
        if document is None:
            return _check(check, title, state="not_read", result="not_run",
                          reason="not run in this run folder")
        result, counts = _result(document.get("findings", []))
        return _check(check, title, state="measured", result=result, counts=counts, values=values,
                      evidence=[str(self.folder / "checks" / f"{name}.json")])

    def from_reading(self, check: str, title: str, capability: str, columns: tuple) -> dict:
        """Report a reading's values; only a positive issue count is a failure."""
        env = self.readings.get(capability)
        if env is None:
            if run_record.declared(self.contract, capability):
                return _check(check, title, state="not_read", result="not_run",
                              reason="no reading saved in this run folder")
            return _check(check, title, state="unavailable", result="not_run",
                          reason=f"{capability} is not declared")
        summary = env.get("summary") or {}
        values = {c: summary[c] for c in columns if c in summary}
        if not columns:
            values = dict(summary)
        read = [v for v in values.values() if v.get("value") is not None]
        state = "not_read" if env.get("status") == "unavailable" or (values and not read) \
            else "measured"
        bad = any((values.get(c) or {}).get("value") for c in
                  ("google_manual_actions", "google_security_issues"))
        return _check(check, title, state=state,
                      result="fail" if bad else "reported" if state == "measured" else "not_run",
                      counts={"rows": len(env.get("rows") or [])}, values=values,
                      evidence=[str(self.folder / "readings" / f"{capability}.json")],
                      reason=env.get("reason"))


def _search(run: _Run) -> list[dict]:
    checks = [
        run.from_reading("search.google_performance", "Google search clicks and impressions",
                         "search_performance", ("google_clicks_7d", "google_impressions_7d")),
        run.from_reading("search.google_index", "Google index totals and issues", "index_totals",
                         ("google_indexed", "google_manual_actions", "google_security_issues")),
        run.from_reading("search.url_inspection", "Indexed share of sampled URLs",
                         "url_inspection", ()),
        run.from_reading("search.sitemaps", "Submitted sitemaps", "sitemaps_status", ()),
        run.from_reading("search.bing", "Bing clicks, impressions and indexed count",
                         "bing_performance",
                         ("bing_clicks_7d", "bing_impressions_7d", "bing_indexed")),
        run.from_reading("search.links", "Linking domains", "links", ("linking_domains",)),
    ]
    audits = []
    for path in sorted((run.folder / "checks").glob("*.json")):
        name = path.stem
        if name == "market":  # third-party estimates are on no scorecard
            continue
        if name == "audit" or name.startswith("audit."):
            audits.append(name)
            continue
        document = run.checks_file(name)
        if not name.startswith("geo-") and isinstance(document, dict) and "findings" in document:
            checks.append(run.from_checks(f"search.{name}", f"Findings of {name}", name))
    if audits:
        checks.append(_audit_check(run, audits))
    return checks


def _audit_check(run: _Run, names: list[str]) -> dict:
    """The audit files of the run as one check: the merged file and the family
    files repeat each other."""
    from ..audit import unique

    findings = unique([f for n in names for f in (run.checks_file(n) or {}).get("findings", [])])
    result, counts = _result(findings)
    return _check("search.audit", "Findings of audit", state="measured", result=result,
                  counts=counts, evidence=[str(run.folder / "checks" / f"{n}.json") for n in names])


def _listings_check(contract, today: str) -> dict:
    report = offsite.listing_report(offsite.load_listings(contract), today)
    if report["listings_live"]["state"] != "measured":
        return _check("geo.listings", "Listings off the site", state="unavailable",
                      result="not_run", reason=report["listings_live"]["reason"])
    result, counts = _result(report["findings"])
    return _check("geo.listings", "Listings off the site", state="measured", result=result,
                  counts={**counts, **report["counts"]},
                  values={"listings_live": report["listings_live"]},
                  evidence=[str(offsite.listings_path(contract))])


def _geo_shared(run: _Run, today: str) -> list[dict]:
    contract = run.contract
    access = run.checks_file("geo-access") or {}
    llms = access.get("llms_txt")
    checks = [
        run.from_checks("geo.access", "Access and eligibility of AI agents", "geo-access",
                        console_setting=access.get("console_setting")),
        run.from_reading("geo.crawler_logs", "Bot hits from access logs", "crawler_logs", ()),
        run.from_reading("geo.ai_sessions", "Sessions from AI assistants (a floor)",
                         "outcomes" if "outcomes" in run.readings else "analytics",
                         ("sessions_ai_7d", "conversions_ai_7d")),
        run.from_checks("geo.integrity", "Integrity of pages and content", "geo-integrity"),
        run.from_checks("geo.content_fit", "Claims against the facts file", "geo-facts-fit"),
        _listings_check(contract, today),
    ]
    if contract.has_module("assistant-surface"):
        checks.append(run.from_checks("geo.assistant_surface", "Assistant surface", "geo-surface"))
        checks.append(run.from_reading("geo.assistant_usage", "Assistant surface calls",
                                       "assistant_usage",
                                       ("assistant_calls_7d", "assistant_error_share")))
    present = (llms or {}).get("present")
    checks.append(_check("geo.llms_txt", "llms.txt presence (a fact, not graded)",
                         state=(llms or {}).get("state", "not_read"),
                         result="reported" if present is not None else "not_run",
                         values={"present": present}, evidence=[llms["evidence"]] if llms else []))
    return checks


def _engine_checks(run: _Run, engine: str, sampled: dict | None, sampled_date: str | None) -> list:
    operator, exposure = engine_table().get(engine, (None, None))
    checks = []
    block = (sampled or {}).get("engines", {}).get(engine)
    if block and block["n"]:
        checks.append(_check(
            f"geo.{engine}.sampled", "Sampled visibility", state="sampled", result="reported",
            counts={"n": block["n"], "planned": block["planned"], "not_read": block["not_read"]},
            values={"mention_rate": block["mention_rate"], "citation_rate": block["citation_rate"],
                    "change": block["change"], "run_date": sampled_date},
            evidence=block["evidence"]))
    else:
        checks.append(_check(f"geo.{engine}.sampled", "Sampled visibility", state="not_read",
                             result="not_run", reason="no sampled answer for this engine"))
    rows = [c for c in matrix() if operator and c["operator"] == operator]
    document = run.checks_file("geo-access")
    fetched = [r for r in (document or {}).get("rows", [])
               if r["agent"] in {c["token"] for c in rows} and r["class"] == "search"]
    if fetched:
        bad = sum(r["answer"] != "ok" or r["robots_allowed"] is False for r in fetched)
        checks.append(_check(f"geo.{engine}.access", "Search crawler access", state="measured",
                             result="fail" if bad else "pass",
                             counts={"requests": len(fetched), "failed": bad},
                             evidence=[str(run.folder / "checks" / "geo-access.json")]))
    else:
        checks.append(_check(f"geo.{engine}.access", "Search crawler access", state="not_read",
                             result="not_run", reason="no access rows for this engine"))
    if exposure:
        columns = {"search_ai_performance": ("google_ai_clicks_7d", "google_ai_impressions_7d"),
                   "bing_ai_performance": ("bing_ai_citations_7d",)}[exposure]
        checks.append(run.from_reading(f"geo.{engine}.exposure", "First-party AI exposure",
                                       exposure, columns))
    return checks


def build(resolved, run_date: str, today: str) -> dict:
    """{"search": {...}, "geo": {...}} from what the run folder and the tracker hold."""
    contract = resolved.contract
    run = _Run(contract, run_date)
    sampled = sampled_date = None
    names: list[str] = []
    try:
        panel = panel_module.load(contract)
    except panel_module.GeoError as exc:
        if exc.code != 3:
            raise
    else:
        names = list(panel["engines"])
        sampled_date = panel_module.latest_run(contract, panel["version"], run_date)
        if sampled_date:
            sampled = panel_module.report(contract, panel, sampled_date)
    for capability, engine in (("search_ai_performance", "google"),
                               ("bing_ai_performance", "copilot")):
        covered = any(engine_table().get(n, (None, None))[1] == capability for n in names)
        if not covered and run_record.declared(contract, capability):
            names.append(engine)
    search = _search(run)
    shared = _geo_shared(run, today)
    engines = {name: _engine_checks(run, name, sampled, sampled_date) for name in names}

    def counts(checks: list[dict]) -> dict:
        return {r: sum(c["result"] == r for c in checks)
                for r in ("pass", "warn", "fail", "reported", "not_run")}

    return {"run_date": run_date,
            "search": {"checks": search, "counts": counts(search)},
            "geo": {"checks": shared, "counts": counts(shared),
                    "engines": {n: {"checks": c, "counts": counts(c)}
                                for n, c in engines.items()}}}
