"""Index-policy consistency: what the project intends against what is served.

For each URL the ``index_policy`` port says index, noindex, redirect or gone.
The engine reads the served page (status, robots meta, X-Robots-Tag, canonical)
and the sitemaps, and reports every disagreement with its catalog id. A page
that could not be read, or a URL the port did not answer, is ``not_read`` and is
never counted as consistent. A sitemap that could not be read in full proves
that a URL is listed, never that it is absent. When this run holds a saved
crawl (``site crawl --save``), internal links to URLs the project intends as
noindex, redirect or gone are counted by source family; without one that part
is "not checked".
"""

from __future__ import annotations

import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from . import envelope, families, live, runstore
from .collectors import BadInput, Unavailable

PORT = "index_policy"


def intentions(resolved, urls: list[str], *, today: str) -> dict:
    """The port's envelope for these URLs, asked with ``--urls <file>``."""
    contract = resolved.contract
    command = contract.adapter(PORT)
    if not command:
        raise Unavailable("adapters.index_policy is not declared")
    end = date.fromisoformat(today) - timedelta(days=1)
    with tempfile.TemporaryDirectory(prefix="creo-seo-") as folder:
        path = Path(folder) / "urls.txt"
        path.write_text("".join(f"{u}\n" for u in urls), encoding="utf-8")
        try:
            env = envelope.run_adapter(
                command, PORT, ["--from", (end - timedelta(days=6)).isoformat(),
                                "--to", end.isoformat(), "--urls", str(path)], cwd=contract.root)
        except envelope.AdapterError as exc:
            raise Unavailable(str(exc)) from None
    if env["status"] == "unavailable":
        raise Unavailable(f"index_policy: {env.get('reason')}")
    return env


def _finding(code: str, catalog_id: str | None, level: str, url: str, family: str | None,
             message: str, *, state: str = "measured", evidence: str | None = None) -> dict:
    return {"id": f"policy.{code}", "catalog_id": catalog_id, "level": level, "family": family,
            "state": state, "url": url, "evidence": evidence or url, "message": message}


def judge(url: str, family: str | None, rule: dict | None, facts: dict,
          listed: bool | None) -> list[dict]:
    """Findings of one URL. ``listed`` is None when absence from the sitemaps is unproven."""
    def add(code, catalog_id, message, level="fail", **more):
        out.append(_finding(code, catalog_id, level, url, family, message, **more))

    out: list[dict] = []
    if rule is None:
        add("no_intention", None, "the index_policy port gave no answer for this URL",
            "warn", state="not_read")
    intended = (rule or {}).get("intended")
    if facts.get("state") == "not_read":
        add("page_not_read", None, f"the page was not read: {facts.get('reason')}", "warn",
            state="not_read")
        if listed and intended in ("noindex", "redirect", "gone"):
            add("sitemap_lists_excluded", "IDX-02",
                f"listed in a sitemap while the project intends {intended}")
        return out

    status, redirected = facts.get("status"), bool(facts.get("chain"))
    noindex = live.noindex_sources(facts)
    served = f"noindex in {' and '.join(noindex)}" if noindex else None
    canonical = facts.get("canonical")
    elsewhere = bool(canonical) and status == 200 and (
        live.canonical_form(canonical) != live.canonical_form(facts["final_url"]))

    if listed and noindex:
        add("noindex_in_sitemap", "IDX-02", f"listed in a sitemap and served with {served}")
    elif listed and intended in ("noindex", "redirect", "gone"):
        add("sitemap_lists_excluded", "IDX-02",
            f"listed in a sitemap while the project intends {intended}")

    if intended == "index":
        if status >= 500:
            add("server_error", "IDX-03", f"intended for the index, answers {status}")
        elif redirected:
            add("unexpected_redirect", "IDX-02",
                f"intended for the index, redirects to {facts['final_url']}")
        elif status != 200:
            add("unexpected_status", "IDX-02", f"intended for the index, answers {status}")
        if noindex and status == 200:
            add("noindex_intended_index", "IDX-02", f"intended for the index, served with {served}")
        if elsewhere:
            add("canonical_elsewhere", "IDX-02",
                f"intended for the index, canonical points at {canonical}")
        if listed is False:
            add("missing_from_sitemaps", "IDX-04", "intended for the index, in no sitemap")
    elif intended == "noindex":
        if status == 200 and not redirected and not noindex:
            add("indexable_intended_noindex", "IDX-02",
                "the project intends noindex, the page is served without it")
    elif intended in ("redirect", "gone"):
        if status == 200 and not redirected:
            add(f"{intended}_answers_200", "IDX-02", f"intended {intended}, answers 200")
        elif intended == "gone" and redirected and status == 200:
            add("gone_redirects", "IDX-02",
                f"intended gone, redirects to {facts['final_url']}", "warn")

    wanted = (rule or {}).get("canonical")
    if (intended == "index" and wanted and canonical and not elsewhere and status == 200
            and live.canonical_form(wanted) != live.canonical_form(canonical)):
        add("canonical_differs_from_rule", "IDX-02",
            f"the project names {wanted} as canonical, the page names {canonical}", "warn")
    claimed = (rule or {}).get("in_sitemap")
    if claimed is True and listed is False and intended != "index":
        add("sitemap_differs_from_rule", "IDX-02",
            "the project says the URL is in a sitemap, no sitemap lists it", "warn")
    return out


def link_findings(contract, links: dict[str, list[str]], rules: dict[str, dict]
                  ) -> tuple[list[dict], list[dict]]:
    """(groups, findings) of internal links that point at excluded URLs.

    A group is one source family (or "other") and one intention; its count is
    the number of (source page, target) links.
    """
    grouped: dict[tuple[str, str], list[tuple[str, str]]] = {}
    for source, targets in sorted(links.items()):
        family = getattr(contract.family_for(source), "id", None) or "other"
        for target in targets:
            key = live.canonical_form(target)
            intended = (rules.get(key) or {}).get("intended")
            if intended in ("noindex", "redirect", "gone") and key != live.canonical_form(source):
                grouped.setdefault((family, intended), []).append((source, target))
    groups, findings = [], []
    for (family, intended), found in sorted(grouped.items()):
        source, target = found[0]
        groups.append({"family": family, "intended": intended, "links": len(found),
                       "targets": len({t for _, t in found}),
                       "example": {"from": source, "to": target}})
        findings.append(_finding(
            f"internal_link_{intended}", "IDX-02", "warn", source,
            None if family == "other" else family,
            f"{len(found)} internal link(s) from {family} pages point at URLs the project "
            f"intends as {intended}, for example {target}"))
    return groups, findings


def _expected_closed(resolved, findings: list[dict], pages: list[dict], *, today: str,
                     base: str | None) -> list[dict]:
    """On a host that is closed before launch, noindex and an authentication
    answer are no failures; a host that is not closed still fails."""
    from .audit import make_context
    from .checks.stage import expected_closed

    context = make_context(resolved, base=base, today=date.fromisoformat(today))
    closed, lines = expected_closed(context)
    refused = {p["url"] for p in pages if p["status"] in (401, 403)}

    def expected(row: dict) -> bool:
        if (urlsplit(row["url"]).hostname or "") not in closed:
            return False
        return row["id"] in ("policy.noindex_intended_index", "policy.noindex_in_sitemap") or (
            row["id"] == "policy.unexpected_status" and row["url"] in refused)

    return lines + [f for f in findings if not expected(f)]


def check(resolved, urls: list[str], *, today: str, base: str | None = None,
          listed: families.Listing | None = None, save: bool = True) -> dict:
    """Compare intention, served page and sitemaps for ``urls``."""
    contract = resolved.contract
    urls = list(dict.fromkeys(urls))
    prelaunch = contract.stage == "prelaunch"
    if not urls and not prelaunch:
        raise BadInput("no URL to check")
    crawled = runstore.load_json(contract, today, "checks/crawl.json") or {}
    links = crawled.get("links") or {}
    targets = [t for found_links in links.values() for t in found_links]
    env = intentions(resolved, list(dict.fromkeys([*urls, *targets])), today=today) if urls else {
        "rows": [], "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    rules = {live.canonical_form(r["url"]): r for r in env["rows"]}
    view = families.view_of(contract, base)
    found = listed or families.listing(contract, base)
    members = {live.canonical_form(u) for u in found.urls}
    findings, pages = [], []
    for url in urls:
        key = live.canonical_form(url)
        rule = rules.get(key)
        family = getattr(contract.family_for(url), "id", None) or (rule or {}).get("family")
        facts = live.page_facts(url, view.policy, view=view)
        in_sitemap = True if key in members else (False if found.complete else None)
        findings += judge(url, family, rule, facts, in_sitemap)
        pages.append({"url": url, "family": family, "intended": (rule or {}).get("intended"),
                      "rule": (rule or {}).get("rule"), "status": facts.get("status"),
                      "in_sitemap": in_sitemap,
                      "state": facts["state"] if rule else "not_read"})
    internal = {"state": "not checked", "reason": "no saved crawl in this run "
                                                  "(site crawl --save)", "groups": []}
    if links:
        groups, more = link_findings(contract, links, rules)
        findings += more
        internal = {"state": "checked", "pages": len(links), "groups": groups,
                    "truncated": bool(crawled.get("truncated")),
                    "unanswered_targets": len({live.canonical_form(t) for t in targets}
                                              - set(rules))}
    if prelaunch:
        findings = _expected_closed(resolved, findings, pages, today=today, base=base)
    disabled = [f for f in findings if f["catalog_id"] in contract.disabled_checks]
    findings = [f for f in findings if f not in disabled]
    read = sum(p["state"] == "measured" for p in pages)
    result = {"checked": len(urls), "read": read, "pages": pages, "findings": findings,
              "disabled": [{**f, "disabled_reason": contract.disabled_checks[f["catalog_id"]]}
                           for f in disabled],
              "sitemaps": None if found.complete else found.problem,
              "internal_links": internal}
    if save:
        runstore.save_json(contract, today, "checks/index-policy.json", {
            "generated_at": env["generated_at"], **result})
    return result
