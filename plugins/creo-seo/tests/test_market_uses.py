"""Market data in content, changes, GEO, weekly, daily, doctor and the board."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from creo_seo import market, market_uses, path as path_module, portfolio
from creo_seo.doctor_checks import market as doctor_market
from creo_seo.resolver import resolve
from test_market import (PLUGIN, TODAY, contract_text, ingest, record, run, without_decision)

SITE = "https://www.example.com"
CAPS = ["market_links", "market_keywords", "market_ranks", "market_ai", "market_crawl",
        "market_serp"]
NEXT_DAY = "2027-01-05"


@pytest.fixture
def project(tmp_path, monkeypatch) -> Path:
    monkeypatch.setenv("CREO_SEO_HOME", str(tmp_path / "home"))
    root = tmp_path / "project"
    shutil.copytree(PLUGIN / "fixtures" / "programmatic-recovery", root)
    target = without_decision(root) / ".creo" / "seo.toml"
    target.write_text(target.read_text() + contract_text(CAPS), encoding="utf-8")
    return root


def put(project, tmp_path, capability, rows=(), totals=None, day=TODAY, **more):
    document = record(totals or {}, list(rows), **more)
    path = tmp_path / f"{capability}.json"
    path.write_text(json.dumps(document))
    return run(project, "data", "ingest", capability, "--file", str(path), "--run-date", day)


def linked(path, domains):
    return {"kind": "linked_page", "url": SITE + path, "linking_domains": domains}


def ranked(keyword, path, position=6, **more):
    return {"kind": "ranked", "keyword": keyword, "url": SITE + path, "position": position, **more}


SERP = [
    {"kind": "keyword", "keyword": "bolt sizes", "volume": 500, "difficulty": 60,
     "parent_topic": "bolts", "intents": ["informational"]},
    {"kind": "question", "question": "what size is an m8 bolt", "volume": 90},
    {"kind": "result", "position": 1, "host": "other.example",
     "url": "https://other.example/a", "result_type": "article", "in_ai_answer": True},
    {"kind": "ai_source", "host": "third.example", "citations": 7},
]


def contract(project):
    return resolve(None, project).contract


# -- records -----------------------------------------------------------------

def test_research_records_public_hosts_one_reading_per_search(project, tmp_path):
    assert put(project, tmp_path, "market_serp", SERP, target="bolt sizes") == 0
    assert put(project, tmp_path, "market_serp", SERP[:1], target="nut sizes") == 0
    found = market_uses.serp_readings(contract(project), TODAY)
    assert set(found) == {"bolt sizes", "nut sizes"}
    assert found["bolt sizes"]["basis"] == "estimate"
    assert put(project, tmp_path, "market_serp", SERP) == 1  # no target
    bad = [{**SERP[2], "url": "https://elsewhere.example/a"}]
    assert put(project, tmp_path, "market_serp", bad, target="x") == 1
    assert put(project, tmp_path, "market_serp", [{**SERP[3], "note": "x"}], target="x") == 1


def test_the_daily_plan_never_reads_research(project):
    for routine in market.ROUTINES:
        plan = market.plan(contract(project), TODAY, routine)
        assert "market_serp" not in [r["capability"] for r in plan["reads"]]


# -- content -----------------------------------------------------------------

def test_the_second_page_is_refused_and_the_override_recorded(project, tmp_path, capsys):
    assert put(project, tmp_path, "market_keywords", [ranked("bolts", "/guides/bolts/")]) == 0
    put(project, tmp_path, "market_serp", SERP, target="bolt sizes")
    toml = project / ".creo" / "seo.toml"
    toml.write_text(toml.read_text().replace("[paths]\n", '[paths]\ndrafts_dir = "drafts"\n'))
    (project / "drafts").mkdir()
    brief = ["content", "brief", "--family", "guides", "--topic", "bolt sizes", "--today", TODAY]
    capsys.readouterr()
    assert run(project, *brief) == 1
    err = capsys.readouterr().err
    assert f"{SITE}/guides/bolts/ already ranks" in err and "--new-page-anyway" in err
    assert run(project, *brief, "--new-page-anyway", "a different reader") == 0
    assert "overridden" in capsys.readouterr().out
    saved = json.loads((project / "docs/seo/runs" / TODAY / "checks/new-page.json").read_text())
    assert saved["overrides"][0]["reason"] == "a different reader"


def test_no_reading_is_not_checked_never_a_pass(project):
    found = market_uses.new_page_check(contract(project), TODAY, "bolt sizes")
    assert found["state"] == "not_checked"


def test_the_brief_carries_research_and_pages_to_link_from(project, tmp_path):
    put(project, tmp_path, "market_serp", SERP, target="bolt sizes")
    put(project, tmp_path, "market_links",
        [linked(f"/guides/g{i}/", i) for i in range(1, 6)] + [linked("/parts/p1/", 99)])
    text = market_uses.brief_research(contract(project), TODAY, "bolt sizes", "guides")
    assert "what size is an m8 bolt" in text and "third.example (7)" in text
    assert "article: other.example (in the AI answer)" in text
    assert text.count(f"- {SITE}/guides/") == 3 and "/parts/p1/" not in text


# -- changes and removal -----------------------------------------------------

def valued(project, tmp_path):
    put(project, tmp_path, "market_links", [linked("/parts/p1/", 12)])
    put(project, tmp_path, "market_keywords", [ranked("m8 bolt", "/parts/p1/")])


OPEN = ["changes", "open", "--family", "parts", "--statement", "retire a part", "--metric",
        "clicks.parts", "--direction", "hold", "--url", "/parts/p1/", "--today", TODAY]


def test_a_removal_of_valued_pages_needs_a_redirect_plan(project, tmp_path, capsys):
    valued(project, tmp_path)
    capsys.readouterr()
    assert run(project, *OPEN, "--affects", "remove") == 1
    err = capsys.readouterr().err
    assert "--redirect-plan" in err and "12 linking domains" in err and "best position 6" in err


def test_without_readings_link_value_blocks_nothing(project, capsys):
    run(project, *OPEN, "--affects", "remove")
    assert "--redirect-plan" not in capsys.readouterr().err


def test_the_removal_check_marks_keep_or_redirect(project, tmp_path, capsys):
    valued(project, tmp_path)
    urls = tmp_path / "urls.txt"
    urls.write_text(f"{SITE}/parts/p1/\n{SITE}/parts/p2/\n")
    capsys.readouterr()
    run(project, "removal", "check", "--urls", str(urls), "--today", TODAY)
    out = capsys.readouterr().out
    assert f"keep or redirect {SITE}/parts/p1/: 12 linking domains" in out
    assert "keep or redirect " + SITE + "/parts/p2/" not in out


def test_near_the_first_page(project, tmp_path):
    put(project, tmp_path, "market_keywords", [
        ranked("a", "/parts/p1/", 4, volume=10), ranked("b", "/parts/p1/", 15, volume=90),
        ranked("c", "/parts/p1/", 3), ranked("d", "/parts/p1/", 16)])
    found = market_uses.near_first_page(contract(project), TODAY)
    assert [r["keyword"] for r in found] == ["b", "a"]
    assert {r["family"] for r in found} == {"parts"} and found[0]["state"] == "estimated"


def test_query_map_columns(project, tmp_path):
    put(project, tmp_path, "market_serp", SERP, target="bolt sizes")
    put(project, tmp_path, "market_links", totals={"authority": 30})
    rows = [{"query": "bolt sizes"}, {"query": "unknown"}]
    assert market_uses.add_query_columns(resolve(None, project), TODAY, rows)
    assert (rows[0]["parent_topic"], rows[0]["intent"], rows[0]["ai_answer"],
            rows[0]["out_of_reach"]) == ("bolts", ["informational"], True, True)
    assert rows[1]["out_of_reach"] is None and rows[1]["parent_topic"] is None


# -- weekly ------------------------------------------------------------------

def test_context_beside_the_verdict(project, tmp_path):
    plan = project / "docs" / "seo" / "PLAN.md"
    plan = contract(project).role_path("plan")
    plan.write_text(plan.read_text() + "\n## Target searches\n- bolt sizes\n")
    months = [{"month": f"2026-{m:02d}", "volume": 20 if m == 1 else 100} for m in range(1, 13)]
    put(project, tmp_path, "market_serp",
        [{"kind": "keyword", "keyword": "bolt sizes", "monthly": months}], target="bolt sizes")
    row = {"kind": "tracked", "keyword": "bolt sizes", "position": 5, "previous_position": 4}
    put(project, tmp_path, "market_ranks", [{**row, "ai_answer": False}], day=TODAY)
    put(project, tmp_path, "market_ranks", [{**row, "ai_answer": True, "rivals": [
        {"host": "rival-one.example", "position": 2, "previous_position": 8}]}], day=NEXT_DAY)
    lines = " | ".join(market_uses.context_lines(contract(project), NEXT_DAY))
    assert "rival-one.example moved above the site" in lines
    assert "an AI answer newly appears" in lines
    assert "lower in January (estimate)" in lines


def test_links_lost_and_gained(project, tmp_path, monkeypatch):
    from creo_seo import live
    from creo_seo.fetch import Response

    def get(url, view, **_):
        status = 404 if "gone" in url else 200
        return Response(url, url, status, {"content-type": "text/html"}, b"<html></html>",
                        [], 0.0), []

    monkeypatch.setattr(live, "get", get)

    def link(domain, change, authority, url=None):
        row = {"kind": "linking_domain", "domain": domain, "change": change,
               "authority": authority}
        return {**row, "url": SITE + url} if url else row

    put(project, tmp_path, "market_links", [
        link("a.example", "lost", 50), link("b.example", "lost", 10),
        link("c.example", "new", 5, "/gone"), link("d.example", "new", 5, "/fine")])
    found = market.check(resolve(None, project), TODAY)
    lost = json.loads(Path(found["lists"]["lost_links"]).read_text())["rows"]
    assert [r["domain"] for r in lost] == ["a.example"]
    (gained,) = [f for f in found["findings"] if f["id"] == "market_gained_links"]
    assert (gained["level"], gained["state"], gained["evidence"]) == ("fail", "measured",
                                                                      SITE + "/gone")


# -- GEO ---------------------------------------------------------------------

def test_panel_and_listing_candidates_write_nothing_else(project, tmp_path, capsys):
    def answer(question, competitors, cited):
        return {"kind": "answer", "question": question, "competitors": competitors,
                "site_cited": cited}

    put(project, tmp_path, "market_ai", [
        answer("which bolt", ["rival-one.example"], False),
        answer("which nut", ["rival-one.example"], True),
        {"kind": "cited_domain", "host": "forum.example", "citations": 9},
        {"kind": "cited_domain", "host": "rival-one.example", "citations": 3},
        {"kind": "cited_page", "url": SITE + "/guides/g1/", "citations": 0, "retrieved": 4}])
    found = market_uses.panel_suggestions(contract(project), TODAY)
    assert [r["question"] for r in found] == ["which bolt"]
    assert [r["host"] for r in market_uses.listing_candidates(contract(project), TODAY)] \
        == ["forum.example"]
    assert market_uses.rewrite_candidates(contract(project), TODAY)[0]["retrieved"] == 4
    panel = contract(project).role_path("prompt_panel")
    before = panel.read_bytes() if panel else None
    assert run(project, "panel", "suggest", "--today", TODAY) == 0
    assert (panel.read_bytes() if panel else None) == before
    capsys.readouterr()
    assert run(project, "geo", "report", "--today", TODAY) in (0, 1)
    assert "retrieved, not cited" in capsys.readouterr().out


def test_a_count_with_retrieved_pages_is_never_called_citations(project, tmp_path):
    put(project, tmp_path, "market_ai", [
        {"kind": "assistant", "assistant": "chatgpt", "citations": 1},
        {"kind": "competitor", "host": "rival-one.example", "assistant": "chatgpt",
         "citations": 20}], {"citations": 1, "includes_retrieved": True})
    found = market.check(resolve(None, project), TODAY)
    (row,) = [f for f in found["findings"] if f["id"] == "market_ai_citations"]
    assert "cited or retrieved" in row["message"] and "citations against" not in row["message"]
    text = "\n".join(market.report(contract(project), TODAY)[1]
                     + market.geo_lines(contract(project), TODAY))
    assert "cited or retrieved" in text and "AI citations" not in text
    assert "cited or retrieved" in market.board_cells(contract(project), TODAY)["ai_answers"]


# -- daily, crawl, doctor, path, board, console ------------------------------

def test_the_daily_plan_lists_unmetered_reads_in_order(project):
    target = project / ".creo" / "seo.toml"
    text = target.read_text()
    for name in ("crawler_logs", "analytics"):
        block = f'[sources.{name}]'
        if block in text:
            start = text.index(block)
            end = text.find("\n[", start + 1)
            text = text[:start] + (text[end + 1:] if end > 0 else "")
        text += f'\n[sources.{name}]\naccess = "mcp"\nprovider = "ahrefs"\n'
    text = text.replace('[sources.market_crawl]\nprovider = "ahrefs"\naccess = "mcp"\n',
                        '[sources.market_crawl]\nprovider = "ahrefs"\naccess = "mcp"\nmetered = false\n')
    target.write_text(text)
    plan = market.plan(contract(project), TODAY, "daily")
    assert [s["step"] for s in plan["steps"]] == ["usage", "crawler_visits", "channel_visits",
                                                 "crawl", "usage_again"]
    assert all(not r["metered"] for r in plan["reads"])


def test_a_capped_crawl_gives_no_whole_site_figure(project, tmp_path):
    rows = [{"kind": "issue", "type": "Orphan page", "count": 40},
            {"kind": "issue", "type": "Broken page", "count": 2}]
    put(project, tmp_path, "market_crawl", rows, {"cap_hit": True, "page_cap": 500})
    found = market.check(resolve(None, project), TODAY)
    (document,) = json.loads(Path(found["lists"]["crawl_second_opinion"]).read_text())["rows"]
    assert [r["type"] for r in document["service"]] == ["Broken page"]
    text = "\n".join(market.report(contract(project), TODAY)[1])
    assert "Orphan page: capped crawl: not reliable" in text and "Orphan page: 40" not in text


def test_doctor_warnings_and_the_path(project, tmp_path):
    usage = {"provider": "ahrefs", "data_date": "2027-01-03", "method": "mcp",
             "units_limit": 1000, "units_used": 900, "key_expiry_date": "2027-01-10",
             "project_exists": False}
    assert ingest(project, tmp_path, "market_usage", usage) == 0
    put(project, tmp_path, "market_ranks",
        [{"kind": "tracked", "keyword": "k", "position": 1, "frozen": True}])
    put(project, tmp_path, "market_crawl", totals={"cap_hit": True})
    def named(day):
        return {c.id for c in doctor_market.checks(resolve(None, project), {"today": day})}

    assert {"market.units_high", "market.key_expiry", "market.tracked_frozen",
            "market.crawl_capped"} <= named(TODAY)
    assert "market.market_ranks.old" in named("2027-02-01")
    assert path_module._market_step(contract(project), TODAY)[0].startswith(
        "market data set-up: no project")


def test_board_and_indexing_order(project, tmp_path, capsys):
    put(project, tmp_path, "market_links", [linked("/parts/p2/", 3)], {"authority": 21})
    assert market.board_cells(contract(project), TODAY)["authority"] == \
        "21 (estimate, 2027-01-03)"
    assert "Authority (estimate)" in "\n".join(portfolio._standing([]))
    rows = market_uses.order_by_links(contract(project), TODAY,
                                      ["/parts/p1/", "/parts/p2/", "/parts/p3/"])
    assert [r["url"] for r in rows] == ["/parts/p2/", "/parts/p1/", "/parts/p3/"]


def test_the_never_list_names_both_limits():
    text = (PLUGIN / "reference/never-list.md").read_text()
    assert "disavow" in text and "competitors or prompts" in text


@pytest.mark.parametrize("skill", ["content", "strategy", "weekly", "geo", "daily", "console",
                                   "portfolio", "setup", "next"])
def test_touched_skills_link_the_reference(skill):
    assert "reference/market-data.md" in (PLUGIN / "skills" / skill / "SKILL.md").read_text()
