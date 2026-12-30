"""robots.txt as policy: classes against the owner's choice, the served file."""

from __future__ import annotations

from creo_seo import audit, checks

from test_audit import context_for, edit, fake_web


def _run(context, name):
    return audit.run_checks(context, {name})["findings"]


def test_registry_maps_catalog_ids_to_functions():
    registry = checks.registry()
    assert [c.name for c in registry["CRW-03"]] == ["robots_groups"]
    assert registry["LOC-01"] and registry["LCH-01"]


def test_search_crawler_blocked_by_accident(copy_fixture, monkeypatch):
    root = copy_fixture("content-locales")
    fake_web(monkeypatch, {"https://www.example.org/robots.txt":
                           (200, {}, "User-agent: OAI-SearchBot\nDisallow: /\n")})
    found = _run(context_for(root), "robots_classes")
    fails = [f for f in found if f["level"] == "fail"]
    assert len(fails) == 1 and "OAI-SearchBot" in fails[0]["message"]
    assert fails[0]["catalog_id"] == "GEO-05"


def test_classes_against_the_recorded_choice(copy_fixture, monkeypatch):
    root = copy_fixture("content-locales")
    edit(root / ".creo/seo.toml", "[policy]",
         '[policy]\nai_crawlers = { training = "block", search = "allow" }')
    fake_web(monkeypatch, {"https://www.example.org/robots.txt":
                           (200, {}, "User-agent: GPTBot\nDisallow: /\n")})
    found = _run(context_for(root), "robots_classes")
    assert any(f["level"] == "warn" and "ClaudeBot" in f["message"] for f in found)
    assert not any(f["level"] == "fail" for f in found)


def test_served_robots_differs_from_the_local_build(copy_fixture, monkeypatch):
    root = copy_fixture("programmatic-recovery")
    own = "User-agent: *\nDisallow: /account/\n"
    fake_web(monkeypatch, {
        "https://www.example.com/robots.txt": (200, {}, own + "\nUser-agent: GPTBot\nDisallow: /\n"),
        "http://localhost:3000/robots.txt": (200, {}, own)})
    found = _run(context_for(root), "robots_served")
    assert [(f["catalog_id"], f["level"]) for f in found] == [("CRW-02", "fail")]
    assert "gptbot" in found[0]["message"]
