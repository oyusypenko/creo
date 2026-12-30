"""The three sample projects: each passes doctor, broken copies are diagnosed."""

from __future__ import annotations

import csv
import json
import re
import tomllib
from xml.etree import ElementTree

import pytest

from creo_seo import doctor, resolver
from conftest import PLUGIN_ROOT, fixture_path, run_cli

FIXTURES = ("programmatic-recovery", "content-locales", "prelaunch")
NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
STANDARD = (PLUGIN_ROOT / "templates" / "runs" / "weekly.csv").read_text().strip().split(",")


@pytest.mark.parametrize("name", FIXTURES)
def test_passes_doctor(name):
    resolved = resolver.resolve(cwd=fixture_path(name))
    assert resolved.warnings == [] and resolved.clamped == [] and resolved.engine_ok
    bad = [c for c in doctor.run(resolved) if c.status == "fail"]
    assert bad == []
    code, out, err = run_cli(["doctor"], cwd=fixture_path(name))
    assert code == 0, out + err


def test_fixtures_differ_as_intended():
    stages = {n: resolver.resolve(cwd=fixture_path(n)).contract for n in FIXTURES}
    assert [c.stage for c in stages.values()] == ["recovery", "growth", "prelaunch"]
    assert len(stages["programmatic-recovery"].families) == 4
    assert len(stages["content-locales"].locales) == 5
    assert stages["prelaunch"].repo["integrate"] == "command"
    assert stages["prelaunch"].source("search_performance") is None


@pytest.mark.parametrize("name", FIXTURES)
def test_project_files(name):
    contract = resolver.resolve(cwd=fixture_path(name)).contract
    with contract.role_path("run_record").open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert list(rows[0])[:len(STANDARD)] == STANDARD
    assert len(rows) == 6 and {r["run_state"] for r in rows} == {"full"}
    rules = contract.role_path("local_rules").read_text()
    assert len(re.findall(r"^## [1-4]\. ", rules, re.M)) == 4
    assert "## To confirm" in contract.role_path("facts").read_text()
    approvals = tomllib.loads(contract.role_path("approvals").read_text())
    ids = {a["id"] for a in approvals.get("approval", [])}
    ledgers = contract.role_path("ledgers_dir")
    actions = [json.loads(x) for x in (ledgers / "console-actions.jsonl").read_text().splitlines()]
    changes = [json.loads(x) for x in (ledgers / "changes.jsonl").read_text().splitlines()]
    assert {a["approval"] for a in actions} <= ids
    assert {r["change_id"] for r in rows if r["change_id"]} <= {c["id"] for c in changes}


@pytest.mark.parametrize("name", FIXTURES)
def test_site(name):
    contract = resolver.resolve(cwd=fixture_path(name)).contract
    site = contract.root / "site"
    pages = sorted(site.rglob("*.html"))
    assert 6 <= len(pages) <= 10
    assert "User-agent: *" in (site / "robots.txt").read_text()
    listed = []
    for child in ElementTree.parse(site / "sitemap.xml").iter(f"{NS}loc"):
        for loc in ElementTree.parse(site / child.text.rsplit("/", 1)[1]).iter(f"{NS}loc"):
            listed.append(loc.text)
    for url in listed:
        assert url.startswith(contract.url)
        assert (site / url[len(contract.url):].lstrip("/") / "index.html").is_file()
    for page in pages:
        text = page.read_text()
        for needed in ("<title>", 'rel="canonical"', 'name="robots"', "application/ld+json"):
            assert needed in text
        if contract.has_module("locales"):
            assert "hreflang=" in text
    covered = {f.id for f in map(contract.family_for, listed) if f}
    assert covered == {f.id for f in contract.families}


BROKEN = [
    # fixture, text to replace, replacement, field named, exit code of doctor
    ("programmatic-recovery", 'stage = "recovery"', 'stage = "broken"', "site.stage", 2),
    ("programmatic-recovery", 'pattern = "^/parts/[^/]+/$"', 'pattern = "^/parts/("', "families[0].pattern", 2),
    ("programmatic-recovery", 'run_record = "docs/seo/runs/weekly.csv"', 'run_record = "docs/seo/none.csv"',
     "paths.run_record", 1),
    ("programmatic-recovery", "python3 scripts/seo/outcomes.py", "scripts/seo/none.sh", "adapters.outcomes", 1),
    ("content-locales", 'url = "https://www.example.org"\n', "", "site.url", 2),
    ("content-locales", 'token_env = "GROWTH_STATS_TOKEN"', 'token_env = "abc.def-123"', "stats.token_env", 2),
    ("content-locales", 'primary = "signup"', 'primary = "lead"', "funnel.primary", 2),
    ("content-locales", '">=2.0, <3.0"', '"<2.0"', "engine.range", 1),
    ("prelaunch", 'land = "scripts/land.sh {branch}"\n', "", "repo.commands.land", 2),
    ("prelaunch", 'stage = "prelaunch"', 'stage = "launch"', "sources", 2),
    ("prelaunch", 'no_fetch_file = "config/no-fetch.txt"', 'no_fetch_file = "../no-fetch.txt"',
     "policy.no_fetch_file", 2),
    ("prelaunch", 'facts = "docs/seo/facts.md"', 'facts = "docs/seo/none.md"', "paths.facts", 1),
]


@pytest.mark.parametrize("name, old, new, field, code", BROKEN)
def test_broken_variant_is_diagnosed(copy_fixture, name, old, new, field, code):
    project = copy_fixture(name)
    path = project / ".creo" / "seo.toml"
    text = path.read_text()
    assert old in text
    path.write_text(text.replace(old, new, 1))
    got, out, err = run_cli(["doctor"], cwd=project)
    assert got == code, out + err
    report = err if code == 2 else out
    assert field in report
    assert str(project) in report
    assert "Traceback" not in out + err


def test_latest_row_of_content_locales_explains_the_unread_bing_total():
    from creo_seo import resolver, run_record
    contract = resolver.resolve(cwd=fixture_path("content-locales")).contract
    last = run_record.read(contract.role_path("run_record"))[-1]
    assert "bing_indexed" in run_record.parse_not_read(last["not_read"])
    assert run_record.row_problems(last, contract) == []
