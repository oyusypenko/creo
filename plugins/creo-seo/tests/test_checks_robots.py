"""robots.txt as policy: classes against the owner's choice, the served file."""

from __future__ import annotations

import pytest

from creo_seo import audit, checks
from creo_seo.cli import main
from creo_seo.contract import ContractError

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


CLOSED = "User-agent: *\nDisallow: /\n"
JSON = {"content-type": "application/json"}


def _second_host(copy_fixture, monkeypatch, pages, extra="", stage="growth"):
    """A site with an open main host and a closed second host, search crawlers allowed."""
    root = copy_fixture("content-locales")
    path = root / ".creo/seo.toml"
    edit(path, 'hosts = ["www.example.org"]', f'hosts = ["www.example.org", "api.example.org"]{extra}')
    edit(path, "[policy]", '[policy]\nai_crawlers = { training = "allow", search = "allow", '
                           'user_triggered = "allow" }')
    edit(path, 'stage = "growth"', f'stage = "{stage}"')
    fake_web(monkeypatch, {
        "https://www.example.org/robots.txt": (200, {}, "User-agent: *\nAllow: /\n"),
        "https://api.example.org/robots.txt": (200, {}, CLOSED), **pages})
    return root


@pytest.mark.parametrize("answer", [(404, {}, ""), (401, JSON, "{}"), (200, JSON, "{}")])
def test_a_closed_host_without_pages_is_no_failure(copy_fixture, monkeypatch, answer):
    root = _second_host(copy_fixture, monkeypatch, {"https://api.example.org/": answer})
    (found,) = _run(context_for(root), "robots_classes")
    assert found["level"] == "info" and "api.example.org" in found["message"]


@pytest.mark.parametrize("answer", [(200, {}, "<p>x</p>"), (403, {}, ""), (503, JSON, "")])
def test_a_closed_host_with_pages_or_unproven_still_fails(copy_fixture, monkeypatch, answer):
    root = _second_host(copy_fixture, monkeypatch, {"https://api.example.org/": answer})
    found = _run(context_for(root), "robots_classes")
    assert {f["level"] for f in found} == {"fail"}
    assert all(f["message"].startswith("api.example.org: ") for f in found)
    assert sum("Googlebot" in f["message"] for f in found) == 1


def test_a_sitemap_entry_proves_pages(copy_fixture, monkeypatch):
    urls = "<urlset><url><loc>https://api.example.org/guide</loc></url></urlset>"
    root = _second_host(copy_fixture, monkeypatch, {
        "https://www.example.org/sitemap.xml": (200, {"content-type": "application/xml"}, urls)})
    assert any(f["level"] == "fail" for f in _run(context_for(root), "robots_classes"))


def test_the_owner_can_name_a_closed_host(copy_fixture, monkeypatch):
    root = _second_host(copy_fixture, monkeypatch, {"https://api.example.org/": (200, {}, "<p>x</p>")},
                        '\nclosed_hosts = ["api.example.org"]')
    assert [f["level"] for f in _run(context_for(root), "robots_classes")] == ["info"]


def test_the_main_host_is_never_excused(copy_fixture, monkeypatch):
    root = _second_host(copy_fixture, monkeypatch, {
        "https://www.example.org/robots.txt": (200, {}, CLOSED)})
    found = _run(context_for(root), "robots_classes")
    assert any(f["level"] == "fail" and f["message"].startswith("www.example.org") for f in found)


def test_the_opening_checklist_leaves_a_host_without_pages_closed(copy_fixture, monkeypatch):
    root = _second_host(copy_fixture, monkeypatch, {}, stage="launch")
    found = _run(context_for(root), "stage_opening")
    assert not [f for f in found if "https://api.example.org" in f["evidence"]]


@pytest.mark.parametrize("answer, code", [((404, {}, ""), 0), ((200, {}, "<p>x</p>"), 1)])
def test_site_robots_of_a_second_host(copy_fixture, monkeypatch, capsys, answer, code):
    root = _second_host(copy_fixture, monkeypatch, {"https://api.example.org/": answer})
    assert main(["--cwd", str(root), "site", "robots", "--url", "https://api.example.org/"]) == code
    text = capsys.readouterr().out
    assert ("nothing to fix" in text) == (code == 0)
    assert ("blocked from the root of api.example.org" in text) == (code == 1)


@pytest.mark.parametrize("host", ["www.example.org", "other.example.org"])
def test_closed_hosts_are_second_hosts_of_the_site(copy_fixture, host):
    root = copy_fixture("content-locales")
    edit(root / ".creo/seo.toml", 'hosts = ["www.example.org"]',
         f'hosts = ["www.example.org"]\nclosed_hosts = ["{host}"]')
    with pytest.raises(ContractError, match="closed_hosts"):
        context_for(root)
