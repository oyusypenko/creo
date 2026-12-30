"""Two scorecards, separate, engines one by one, no composite."""

from __future__ import annotations

from creo_seo import envelope, runstore
from creo_seo.resolver import resolve
from test_geo_common import cli, project


def test_report_without_data(copy_fixture):
    result = cli(project(copy_fixture), "geo", "report")["scorecards"]
    assert set(result) == {"run_date", "search", "geo"}
    assert set(result["geo"]["engines"]) == {"chatgpt", "perplexity"}
    search = {c["id"]: c for c in result["search"]["checks"]}
    assert search["search.google_performance"]["state"] == "not_read"
    assert search["search.sitemaps"]["state"] == "unavailable"
    assert all(c["result"] != "pass" for c in search.values())


def test_engines_with_exposure_are_listed(copy_fixture):
    root = project(copy_fixture, extra='\n[sources.bing_ai_performance]\naccess = "csv"\n')
    contract = resolve(None, root).contract
    env = envelope.make("bing_ai_performance", [], source="x", access="csv",
                        summary={"bing_ai_citations_7d": envelope.value(3)})
    runstore.save_reading(contract, "2026-01-15", "bing_ai_performance", env)
    engines = cli(root, "geo", "report")["scorecards"]["geo"]["engines"]
    checks = {c["id"]: c for c in engines["copilot"]["checks"]}
    assert checks["geo.copilot.exposure"]["values"]["bing_ai_citations_7d"]["value"] == 3
    assert "geo.chatgpt.exposure" not in {c["id"] for c in engines["chatgpt"]["checks"]}


def test_engine_table_is_data_and_names_operators_of_the_crawler_matrix():
    from creo_seo.geo import matrix, scorecards

    operators = {c["operator"] for c in matrix()}
    table = scorecards.engine_table()
    assert table and {operator for operator, _ in table.values()} <= operators
