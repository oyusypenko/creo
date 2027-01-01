"""Market data as a full source: the decision, the joined checks, ranking and the audit."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from creo_seo import live, market, market_joined, runstore
from creo_seo.analyze import queue
from creo_seo.fetch import FetchError, Response
from creo_seo.resolver import resolve
from test_market import (CAPS, PLUGIN, TODAY, contract_text, ingest, record, run,
                         without_decision)

SITE = "https://www.example.com"


def page(body: str = "", head: str = "") -> str:
    return f"<html><head><title>t</title>{head}</head><body>{body}</body></html>"


def sitemap(urls) -> str:
    rows = "".join(f"<url><loc>{u}</loc></url>" for u in urls)
    return f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{rows}</urlset>'


@pytest.fixture
def web(monkeypatch) -> dict:
    """The engine's fetch, answered from a table of path to (status, headers, body)."""
    table: dict = {"/robots.txt": (200, {}, "User-agent: *\nDisallow: /private/\n")}
    listed = [f"{SITE}/parts/p{i}/" for i in range(12)] + [f"{SITE}/guides/g1/"]
    table["/sitemap.xml"] = (200, {}, sitemap(listed))

    def get(url, view, **_):
        path = "/" + url.split("/", 3)[3] if url.count("/") > 2 else "/"
        if path not in table:
            raise FetchError("no answer")
        chain, current = [], url
        entry = table[path]
        while entry[0] in (301, 302):
            chain.append((current, entry[0]))
            current = SITE + entry[1]["location"]
            entry = table[entry[1]["location"]]
        status, headers, body = entry
        return Response(url, current, status, {"content-type": "text/html", **headers},
                        body.encode(), [], 0.0), chain

    monkeypatch.setattr(live, "get", get)
    return table


@pytest.fixture
def project(tmp_path, monkeypatch) -> Path:
    monkeypatch.setenv("CREO_SEO_HOME", str(tmp_path / "home"))
    root = tmp_path / "project"
    shutil.copytree(PLUGIN / "fixtures" / "programmatic-recovery", root)
    target = without_decision(root) / ".creo" / "seo.toml"
    target.write_text(target.read_text() + contract_text(), encoding="utf-8")
    return root


def linked(path: str, domains: int) -> dict:
    return {"kind": "linked_page", "url": SITE + path, "linking_domains": domains}


def ranked(keyword: str, path: str, **more) -> dict:
    return {"kind": "ranked", "keyword": keyword, "url": SITE + path, **more}


def cited(path: str, citations: int = 3) -> dict:
    return {"kind": "cited_page", "url": SITE + path, "assistant": "chatgpt",
            "citations": citations}


def seed(project, tmp_path, links=(), keywords=(), ai=(), totals=None) -> None:
    for capability, rows in (("market_links", links), ("market_keywords", keywords),
                             ("market_ai", ai)):
        assert ingest(project, tmp_path, capability,
                      record((totals or {}).get(capability, {}), list(rows))) == 0


def checked(project) -> dict:
    return market.check(resolve(None, project), TODAY)


def by_url(found: dict, name: str) -> dict:
    return {r["evidence"]: r for r in found["findings"]
            if r["id"] == name and r["state"] == "measured"}


def listed(found: dict, name: str) -> list:
    return json.loads(Path(found["lists"][name]).read_text())["rows"]


# -- the decision ------------------------------------------------------------

@pytest.mark.parametrize("extra,undecided", [
    ("", True), ('\n[market]\nservice = "none"\n', False),
    ('\n[sources.market_links]\naccess = "none"\n', False),
    ('\n[sources.market_links]\naccess = "mcp"\n', False)])
def test_the_decision(tmp_path, monkeypatch, capsys, extra, undecided):
    monkeypatch.setenv("CREO_SEO_HOME", str(tmp_path / "home"))
    root = tmp_path / "p"
    shutil.copytree(PLUGIN / "fixtures" / "programmatic-recovery", root)
    with (without_decision(root) / ".creo" / "seo.toml").open("a") as handle:
        handle.write(extra)
    resolved = resolve(None, root)
    assert market.undecided(resolved.contract) is undecided
    run(root, "doctor")
    assert ("market data is undecided" in capsys.readouterr().out) is undecided
    run(root, "ops", "path", "--today", TODAY)
    assert ("market data: undecided" in capsys.readouterr().out) is undecided
    run(root, "baseline", "start", "--today", TODAY)
    assert ("market data is undecided" in capsys.readouterr().out) is undecided


def test_none_beside_a_declared_source_is_an_error(project, capsys):
    target = project / ".creo" / "seo.toml"
    target.write_text(target.read_text().replace("[market]\n", '[market]\nservice = "none"\n'))
    assert run(project, "resolve") == 2


# -- levels ------------------------------------------------------------------

def test_an_estimate_alone_never_fails():
    out = market._Result()
    out.add("market_authority", "fail", "m", "e")
    out.add("market_link_value", "fail", "m", "e", state="measured")
    assert [f["level"] for f in out.findings] == ["warn", "fail"]


# -- link value, unusable pages, index policy ---------------------------------

def test_link_value_lost(project, tmp_path, web):
    web.update({
        "/parts/hop/": (301, {"location": "/parts/mid/"}, ""),
        "/parts/mid/": (301, {"location": "/parts/ok/"}, ""),
        "/parts/one/": (301, {"location": "/parts/ok/"}, ""),
        "/parts/ok/": (200, {}, page()),
        "/parts/err/": (503, {}, ""),
        "/parts/hidden/": (200, {}, page(head='<meta name="robots" content="noindex">')),
        "/parts/moved/": (200, {}, page(head=f'<link rel="canonical" href="{SITE}/parts/ok/">')),
        "/private/x/": (200, {}, page())})
    seed(project, tmp_path, links=[linked(p, 5) for p in (
        "/parts/hop/", "/parts/one/", "/parts/ok/", "/parts/err/", "/parts/hidden/",
        "/parts/moved/", "/private/x/", "/parts/silent/")])
    found = checked(project)
    rows = by_url(found, "market_link_value")
    assert {u.removeprefix(SITE): r["level"] for u, r in rows.items()} == {
        "/parts/hop/": "warn", "/parts/err/": "fail", "/parts/hidden/": "fail",
        "/parts/moved/": "fail", "/private/x/": "fail"}
    assert rows[SITE + "/parts/err/"]["family"] == "parts"
    assert rows[SITE + "/parts/err/"]["catalog_id"] == "TRU-06"
    assert any("1 page(s) could not be fetched" in n for n in found["notes"])


def test_at_most_fifty_linked_pages_are_fetched(project, tmp_path, web, monkeypatch):
    web.update({f"/parts/x{i}/": (503, {}, "") for i in range(60)})
    seed(project, tmp_path, links=[linked(f"/parts/x{i}/", 100 - i) for i in range(60)])
    found = checked(project)
    assert len(by_url(found, "market_link_value")) == market_joined.PAGE_CAP
    assert any("10 page(s) were not checked" in n for n in found["notes"])


def test_cited_and_ranking_pages_that_cannot_be_used(project, tmp_path, web, capsys):
    web.update({"/guides/gone/": (404, {}, ""), "/guides/gate/": (401, {}, ""),
                "/guides/ok/": (200, {}, page())})
    seed(project, tmp_path, keywords=[ranked("bolt sizes", "/guides/gone/")],
         ai=[cited("/guides/gate/"), cited("/guides/ok/"), cited("/guides/silent/", 0)])
    found = checked(project)
    rows = by_url(found, "market_page_problems")
    assert set(rows) == {SITE + "/guides/gone/", SITE + "/guides/gate/"}
    assert {r["level"] for r in rows.values()} == {"fail"}
    assert "behind a gate" in rows[SITE + "/guides/gate/"]["message"]
    assert run(project, "geo", "report", "--today", TODAY) in (0, 1)
    out = capsys.readouterr().out
    assert f"cited page that cannot be used: {SITE}/guides/gate/" in out
    assert f"cannot be used: {SITE}/guides/gone/" not in out


def test_pages_the_policy_excludes_are_a_decision(project, tmp_path, web):
    web["/parts/discontinued-1/"] = (200, {}, page(head='<meta name="robots" content="noindex">'))
    seed(project, tmp_path, links=[linked("/parts/discontinued-1/", 7)])
    found = checked(project)
    assert by_url(found, "market_link_value") == {}
    (row,) = by_url(found, "market_policy").values()
    assert (row["level"], row["kind"], row["owner_action"], row["family"]) == (
        "warn", "decision", True, "parts")
    assert "1 page(s)" in row["message"] and "7 linking domain(s)" in row["message"]


def test_without_an_index_policy_the_decision_check_is_not_read(project, tmp_path, web):
    target = project / ".creo" / "seo.toml"
    target.write_text(target.read_text().replace(
        'index_policy = "python3 scripts/seo/index_policy.py"\n', ""))
    seed(project, tmp_path, links=[linked("/parts/p1/", 2)])
    found = checked(project)
    assert "market_policy" not in found["checks_run"]


# -- families ----------------------------------------------------------------

def test_family_presence(project, tmp_path, web, capsys):
    seed(project, tmp_path, links=[linked("/guides/g1/", 4)],
         keywords=[ranked("bolt sizes", "/guides/g1/")], ai=[cited("/guides/g1/")])
    web["/guides/g1/"] = (200, {}, page())
    found = checked(project)
    table = {r["family"]: r for r in listed(found, "family_presence")}
    assert table["parts"] == {"family": "parts", "listed": 12, "indexed": None, "ranked": 0,
                              "linking_domains": 0, "cited_pages": 0}
    assert (table["guides"]["ranked"], table["guides"]["linking_domains"],
            table["guides"]["cited_pages"]) == (1, 4, 1)
    (row,) = [f for f in found["findings"] if f["id"] == "market_presence"]
    assert (row["family"], row["level"], row["catalog_id"]) == ("parts", "warn", "TRU-07")
    assert run(project, "market", "families", "--today", TODAY) == 0
    assert "parts: listed 12, indexed not read" in capsys.readouterr().out
    assert run(project, "audit", "run", "--family", "guides", "--today", TODAY) in (0, 1)
    out = capsys.readouterr().out
    assert "market guides: listed 1, indexed not read, searches ranked 1" in out
    assert "not run TRU-07: run by market check" in out


def test_a_column_not_read_is_no_finding(project, tmp_path, web):
    seed(project, tmp_path, links=[linked("/guides/g1/", 4)])
    web["/guides/g1/"] = (200, {}, page())
    found = checked(project)
    assert "market_presence" not in found["checks_run"]
    assert {r["family"]: r for r in listed(found, "family_presence")}["parts"]["ranked"] is None


# -- second opinion, readings used, suggestions ------------------------------

def test_the_crawl_is_a_second_opinion_not_a_finding(project, tmp_path, web):
    runstore.save_json(resolve(None, project).contract, TODAY, "checks/audit.json", {
        "findings": [{"catalog_id": "IDX-02", "level": "fail", "family": "parts",
                      "message": "m", "evidence": SITE + "/parts/p1/"}]})
    assert ingest(project, tmp_path, "market_crawl", record(
        {"reached": True}, [{"kind": "issue", "type": "Broken page", "count": 3,
                             "urls": [SITE + "/parts/p1/"]}])) == 0
    found = checked(project)
    (document,) = listed(found, "crawl_second_opinion")
    assert document["service"][0]["urls"] and document["engine"][0]["catalog_id"] == "IDX-02"
    assert not [f for f in found["findings"] if "Broken page" in f["message"]]
    assert found["readings_used"]["market_crawler"][0]["age_days"] == 1


@pytest.mark.parametrize("urls", [["https://other.example/x"], [SITE + "/a"] * 11])
def test_crawl_sample_urls_are_own_and_at_most_ten(project, tmp_path, urls):
    assert ingest(project, tmp_path, "market_crawl", record(
        {}, [{"kind": "issue", "type": "t", "count": 1, "urls": urls}])) == 1


def test_competitor_suggestions(project, tmp_path, capsys):
    target = project / ".creo" / "seo.toml"
    text = target.read_text()
    target.write_text(text.replace(contract_text().split("[market]\n")[1], "units_per_month = 1000\n"))
    assert ingest(project, tmp_path, "market_keywords", record({}, [
        {"kind": "competing_site", "host": "other.example", "shared_keywords": 12}])) == 0
    before = target.read_text()
    assert run(project, "market", "plan", "--today", TODAY) == 0
    assert "suggested competitor" in capsys.readouterr().out
    assert target.read_text() == before
    plan = market.plan(resolve(None, project).contract, TODAY)
    assert [s["host"] for s in plan["suggestions"]] == ["other.example"]
    assert "competing_sites" in [s["step"] for s in plan["steps"]]


# -- the audit routine and crawler visits ------------------------------------

def test_the_audit_routine_reads_only_what_is_old_and_within_the_cap(project, tmp_path):
    seed(project, tmp_path)
    contract = resolve(None, project).contract
    plan = market.plan(contract, TODAY, "audit")
    due = {r["capability"] for r in plan["reads"] if r["due"]}
    assert due == {"market_ranks", "market_crawl"}
    assert {c for s in plan["steps"] for c in s["capabilities"]} == due | {market.CONSOLE}
    later = market.plan(contract, "2027-02-20", "audit")
    assert all(r["due"] for r in later["reads"])
    assert ingest(project, tmp_path, "market_ranks", record({}, [], units_used=5000)) == 0
    assert not any(r["due"] for r in market.plan(contract, TODAY, "audit")["reads"])


def test_crawler_visits_are_stored_as_measured_records(project, tmp_path):
    target = project / ".creo" / "seo.toml"
    target.write_text(target.read_text().replace('[sources.crawler_logs]\naccess = "none"',
                                                 '[sources.crawler_logs]\naccess = "mcp"'))
    plan = market.plan(resolve(None, project).contract, TODAY, "audit")
    assert plan["steps"][-1]["step"] == "crawler_visits"
    visits = {"capability": "crawler_logs", "console": "connector", "report": "bot status codes",
              "property": None, "filters": "2xx, 5xx", "date_range": None, "timezone": "UTC",
              "retrieved_at": f"{TODAY}T08:00:00Z", "data_through": "2027-01-03",
              "method": "table cells", "rows_seen": 1, "rows_reported": 1, "truncated": False,
              "not_read": [], "state": "measured", "status": "ok", "signed_in": True,
              "totals": {}, "rows": [{"bot": "Googlebot", "status_class": "5xx", "hits": 4}],
              "second_reading": None}
    assert ingest(project, tmp_path, "crawler_logs", visits) == 0
    stored = runstore.load_reading(resolve(None, project).contract, TODAY, "crawler_logs")
    assert stored["access"] == "mcp" and "basis" not in stored


# -- ranking -----------------------------------------------------------------

def test_the_queue_breaks_ties_with_estimates_only(project, tmp_path, web):
    items = [{"family": f, "kind": "content", "evidence": "e", "direction": "up"}
             for f in ("parts", "categories")]
    items[1]["page"] = "/categories/c1/"
    resolved = resolve(None, project)
    plain = queue.build(resolved, TODAY, TODAY, items)
    assert [e["family"] for e in plain["items"]] == ["parts", "categories"]
    assert "gap_volume" not in plain["items"][0]
    seed(project, tmp_path, links=[linked("/categories/c1/", 4)], keywords=[
        {"kind": "ranked", "host": "rival-one.example", "keyword": "k", "volume": 300,
         "url": "https://rival-one.example/categories/k/"},
        ranked("own", "/parts/p1/")])
    found = queue.build(resolved, TODAY, TODAY, items)
    assert [e["family"] for e in found["items"]] == ["categories", "parts"]
    first = found["items"][0]
    assert first["gap_volume"] == {**first["gap_volume"], "value": 300, "state": "estimated"}
    assert first["linking_domains"]["value"] == 4
    assert [e["eligible"] for e in found["items"]] == [True, True]
    assert found["run_gate"] == plain["run_gate"]


def test_the_connector_file_names_no_tool_the_documentation_does_not_list():
    import re
    text = (PLUGIN / "reference/console-recipes/ahrefs-connector.md").read_text()
    known = {"subscription-info-limits-and-usage", "batch-analysis", "serp-overview",
             "public-crawler-ip-ranges", "management-projects",
             "brand-radar-custom-prompts"}  # the last one is an add-on, not a tool
    groups = {
        "site-explorer": "metrics domain-rating backlinks-stats referring-domains all-backlinks "
        "broken-backlinks pages-by-backlinks organic-keywords top-pages pages-by-traffic "
        "organic-competitors ai-responses-count refdomains-history anchors",
        "keywords-explorer": "overview matching-terms",
        "rank-tracker": "overview competitors-overview serp-overview",
        "site-audit": "projects issues page-explorer",
        "brand-radar": "citations-overview-entities mentions-overview-entities "
        "sov-overview-entities cited-pages-entities cited-domains-entities ai-responses-entities",
        "bot-analytics": "stats crawlers crawled-pages-by-crawler status-codes",
        "web-analytics": "source-channels stats",
        "management": "projects-create projects-delete project-keywords-add "
        "project-competitors-create brand-radar-reports-create brand-radar-prompts-create"}
    known |= {f"{g}-{n}" for g, names in groups.items() for n in names.split()}
    prefixes = tuple(f"{g}-" for g in groups)
    named = {m for m in re.findall(r"`([a-z]+(?:-[a-z]+)+)`", text) if m.startswith(prefixes)}
    assert named <= known, named - known
    assert "histogram" in text and "whether or not it was cited" in text


@pytest.mark.parametrize("skill", ["baseline", "audit", "geo", "market", "strategy", "weekly",
                                   "setup"])
def test_skills_link_the_market_data_reference(skill):
    assert "reference/market-data.md" in (PLUGIN / "skills" / skill / "SKILL.md").read_text()


def test_the_market_skill_links_the_connector_file():
    assert "ahrefs-connector.md" not in (PLUGIN / "skills/market/SKILL.md").read_text()
    assert "<provider>-connector.md" in (PLUGIN / "skills/market/SKILL.md").read_text()
