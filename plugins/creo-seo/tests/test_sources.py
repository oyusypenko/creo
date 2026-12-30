from datetime import date

import pytest

from creo_seo import sources
from creo_seo.collectors import BadInput, Unavailable
from creo_seo.contract import CAPABILITIES
from creo_seo.resolver import resolve


@pytest.fixture
def project(copy_fixture, monkeypatch, tmp_path):
    monkeypatch.setenv("CREO_SEO_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("CREO_SEO_CREDENTIALS_FILE", raising=False)
    return lambda name: resolve(cwd=copy_fixture(name))


def test_plan_covers_every_capability_without_values(project, monkeypatch):
    monkeypatch.setenv("GSC_KEY_FILE", "/secret/place.json")
    monkeypatch.delenv("BING_WEBMASTER_KEY_FILE", raising=False)
    entries = {e["capability"]: e for e in sources.plan(project("content-locales"))}
    assert list(entries) == list(CAPABILITIES)
    assert entries["search_performance"]["reader"] == "script"
    assert entries["search_performance"]["credentials"] == [{"env": "GSC_KEY_FILE", "present": True}]
    assert entries["bing_performance"]["credentials"][0]["present"] is False
    assert entries["outcomes"]["credentials"][0]["env"] == "GROWTH_STATS_TOKEN"
    assert entries["links"] == {"capability": "links", "declared": False, "access": None,
                                "reader": "none", "detail": "not declared", "recipe": None,
                                "credentials": []}
    assert entries["algorithm_updates"]["reader"] == "built in"
    assert "/secret/place.json" not in str(entries)


def test_browser_sources_name_their_recipe(project):
    entries = {e["capability"]: e for e in sources.plan(project("programmatic-recovery"))}
    assert entries["bing_performance"]["recipe"].endswith("bing-webmaster.md")
    assert entries["outcomes"]["reader"] == "adapter"


def test_read_refuses_agent_routes_and_undeclared(project):
    resolved = project("programmatic-recovery")
    window = dict(start=date(2027, 1, 1), end=date(2027, 1, 7), run_date="x", today="x")
    with pytest.raises(sources.AgentRead, match="data ingest search_performance"):
        sources.read(resolved, "search_performance", **window)
    with pytest.raises(Unavailable, match="not declared"):
        sources.read(resolved, "links", **window)
    with pytest.raises(BadInput):
        sources.read(resolved, "nonsense", **window)
