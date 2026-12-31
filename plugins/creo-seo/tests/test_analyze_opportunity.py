"""Converting pages with little AI exposure, and the opportunity ranking."""

from __future__ import annotations

import json

from creo_seo.analyze import opportunity

from test_analyze_support import BASE, RUN, project  # noqa: F401

INPUTS = {"target_position": 3, "customer_value": 200, "families": {"parts": {"effort_days": 2}}}


def test_converting_candidates(project):
    found = opportunity.converting_pages(project.resolved, RUN)
    assert [c["family"] for c in found["candidates"]] == ["categories"]
    assert found["candidates"][0]["inferred"] is True
    assert found["candidates"][0]["conversions"]["value"] == 4
    assert found["undetermined"] == []


def test_unread_column_is_not_little(project):
    project.path("bing_ai_performance").unlink()
    found = opportunity.converting_pages(project.resolved, RUN)
    assert found["candidates"] == []
    assert "bing_ai" in next(u["why"] for u in found["undetermined"] if u["family"] == "categories")


def test_converting_needs_outcomes(project):
    project.edit_contract('[sources.outcomes]\naccess = "command"', '[sources.outcomes]\naccess = "none"')
    assert opportunity.converting_pages(project.resolved, RUN)["state"] == "unavailable"


def test_formula_from_the_sites_own_numbers(project):
    found = opportunity.opportunity(project.resolved, RUN, inputs=INPUTS)
    first = found["items"][0]
    assert first["page"] == BASE + "/parts/z/" and first["rank"] == 1
    assert first["inputs"]["median_ctr"]["value"] == 0.06
    assert first["inputs"]["rate_to_primary"]["level"] == "family"
    # 2800 impressions x (0.06 - 0.02) x 50/1040 x 5/50 x 200
    assert first["opportunity"]["state"] == "estimated"
    assert abs(first["opportunity"]["value"] - 2800 * 0.04 * (50 / 1040) * 0.1 * 200) < 0.1
    assert abs(first["priority"]["value"] - first["opportunity"]["value"] / 2) < 0.01
    assert "confidence not supplied: 1 used" in first["notes"]


def test_missing_numbers_are_named(project):
    found = opportunity.opportunity(project.resolved, RUN)
    reason = found["items"][0]["opportunity"]["reason"]
    assert reason.startswith("cannot rank:") and "customer value" in reason
    assert "target position" in reason
    assert all(i["rank"] is None for i in found["items"])
    guides = opportunity.opportunity(project.resolved, RUN, inputs=INPUTS)["items"]
    at_five = next(i for i in guides if i["page"].endswith("/guides/a/"))
    assert at_five["cannot_rank"] == ["effort in days"]
    json.dumps(found, allow_nan=False)


def test_no_median_from_too_few_pages(project):
    found = opportunity.opportunity(project.resolved, RUN,
                                    inputs={**INPUTS, "target_position": 1})
    assert "median CTR at position 1" in found["items"][0]["opportunity"]["reason"]


def test_landing_report_gives_page_level(project):
    path = project.path("x").parents[1] / "panel" / "landing.json"
    path.parent.mkdir()
    path.write_text(json.dumps({
        "report": "landing", "query": {"from": "2026-11-30", "to": "2026-12-27"},
        "columns": ["path", "channel", "sessions", "signup", "paid"],
        "rows": [["/parts/z/", "organic_search", 100, 20, 10]]}))
    first = opportunity.opportunity(project.resolved, RUN, inputs=INPUTS)["items"][0]
    assert first["inputs"]["rate_to_primary"]["level"] == "page"
    assert first["inputs"]["rate_to_primary"]["value"] == 0.2


def test_query_map_gives_missing_positions_and_medians(project):
    pages = [BASE + "/parts/z/", BASE + "/guides/a/"]
    rows = [{"query": f"q{i}", "page": pages[0], "impressions": 100 + i, "clicks": 9,
             "position": 1.0} for i in range(3)]
    before = opportunity.opportunity(project.resolved, RUN, inputs={**INPUTS, "target_position": 1})
    assert "median CTR at position 1" in before["items"][0]["opportunity"]["reason"]
    path = project.path("x").parents[1] / "lists" / "query-map.json"
    path.parent.mkdir()
    path.write_text(json.dumps({"port": "query_map", "rows": rows}))
    after = opportunity.opportunity(project.resolved, RUN, inputs={**INPUTS, "target_position": 1})
    item = next(i for i in after["items"] if i["page"] == pages[0])
    assert item["inputs"]["median_ctr"]["query_rows"] == 3
    assert item["opportunity"]["value"] > 0
    assert [q["query"] for q in item["inputs"]["queries"]] == ["q2", "q1", "q0"]
    assert f"{RUN}/lists/query-map.json" in item["evidence"]
