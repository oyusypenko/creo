"""The query map: filtering, priority, brand split, raw file, truncation."""

import json
import shutil
import zipfile
from pathlib import Path

import pytest

from conftest import run_cli
from creo_seo import cli
from creo_seo.collectors import exports, gsc
from creo_seo.research import query_map
from creo_seo.resolver import resolve

DATA = Path(__file__).parent / "data" / "research"
TODAY = "2026-12-30"


@pytest.fixture
def project(copy_fixture, monkeypatch, tmp_path):
    monkeypatch.setenv("CREO_SEO_HOME", str(tmp_path / "home"))
    return copy_fixture("programmatic-recovery")


def edit(project, old, new):
    path = project / ".creo" / "seo.toml"
    text = path.read_text()
    assert old in text
    path.write_text(text.replace(old, new, 1))


def run_folder(project):
    return project / "docs/seo/runs" / TODAY


def make(project, *extra):
    return run_cli(["--json", "research", "query-map", "--today", TODAY, *extra], cwd=project)


def test_full_map_from_a_joined_export(project):
    target = run_folder(project) / "exports"
    target.mkdir(parents=True)
    shutil.copy(DATA / "query_page.csv", target / "search_performance.csv")
    code, out, err = make(project)
    assert code == 0, err
    result = json.loads(out)["result"]
    by_key = {(r["query"], r["family"]): r for r in result["rows"]}
    guide = by_key["sample widget guide", "guides"]
    assert (guide["impressions"], guide["clicks"], guide["position"]) == (100, 2, 9.6)
    assert guide["priority"] == "P0"
    assert by_key["blue bolt", "parts"]["priority"] == "P1"
    assert by_key["sample widget guide", "categories"]["priority"] == "P2"
    assert by_key["partsbin sample", None]["priority"] == "P3"
    assert result["counts"] == {"input": 6, "below_minimum": 1, "excluded": 0,
                                "unreadable": 1, "kept": 4}
    assert [c["query"] for c in result["competing"]] == ["sample widget guide"]
    assert [p["page"] for p in result["no_click_pages"]] == [
        "https://www.example.com/parts/blue-bolt/"]
    assert result["brand_split"] == {"available": False, "reason": "brand split not available"}
    raw = json.loads((run_folder(project) / "lists/query-map.raw.json").read_text())
    assert len(raw["query_page"]) == 7


def test_brand_terms_and_exclude_leave_the_raw_file_whole(project):
    edit(project, 'property = "sc-domain:example.com"',
         'property = "sc-domain:example.com"\nbrand_terms = ["PartsBin"]')
    code, out, err = make(project, "--file", str(DATA / "query_page.csv"), "--exclude", "bolt")
    assert code == 0, err
    result = json.loads(out)["result"]
    assert result["brand_split"]["branded"] == {"queries": 1, "impressions": 120, "clicks": 9}
    assert not any("bolt" in r["query"] for r in result["rows"])
    assert "blue bolt" in (run_folder(project) / "lists/query-map.raw.json").read_text()


def test_console_export_has_no_join(project):
    target = run_folder(project) / "exports"
    target.mkdir(parents=True)
    with zipfile.ZipFile(target / "search_performance.zip", "w") as archive:
        archive.write(DATA / "Queries.csv", "Queries.csv")
        archive.write(DATA / "Pages.csv", "Pages.csv")
    code, out, err = make(project)
    assert code == 0, err
    result = json.loads(out)["result"]
    assert result["groups"] is None and result["competing"] is None
    assert result["rows"][0]["page"] is None and result["status"] == "partial"
    assert len(result["no_click_pages"]) == 1


def test_browser_access_without_a_file_exits_3(project):
    code, _, err = make(project)
    assert code == 3 and "search_performance.zip" in err
    assert not run_folder(project).exists()


def test_undeclared_source_exits_3(project):
    edit(project, '[sources.search_performance]\nprovider = "google-search-console"\n'
                  'access = "browser"', '[sources.search_performance]\naccess = "none"')
    assert make(project)[0] == 3


def test_exactly_1000_rows_is_truncated(project, tmp_path):
    lines = ["Query,Page,Clicks,Impressions,Position"]
    lines += [f"q{n},https://www.example.com/parts/p{n}/,0,20,5" for n in range(1000)]
    path = tmp_path / "cut.csv"
    path.write_text("\n".join(lines) + "\n")
    contract = resolve(None, project).contract
    result = query_map.build(contract, query_map.from_tables(exports.read_tables([path])),
                             access="csv")
    assert result["truncated"] and result["status"] == "partial"
    assert any("exactly 1000 rows" in c for c in result["caveats"])


def test_api_access_uses_the_engine_client(project, monkeypatch, capsys):
    edit(project, 'access = "browser"', 'access = "api"')
    seen = []

    def fake_query(service, site, body):
        seen.append(body["dimensions"])
        keys = ["blue bolt", "https://www.example.com/parts/blue-bolt/"]
        return [{"keys": keys if len(body["dimensions"]) == 2 else keys[1:],
                 "clicks": 0, "impressions": 150, "position": 6.0}]

    monkeypatch.setattr(gsc, "build_service", lambda source: object())
    monkeypatch.setattr(gsc, "query", fake_query)
    code = cli.main(["--cwd", str(project), "--json", "research", "query-map", "--today", TODAY])
    result = json.loads(capsys.readouterr().out)["result"]
    assert code == 0 and seen == [["query", "page"], ["page"]]
    assert result["access"] == "api" and result["window"]["to"] == "2026-12-27"
    assert result["rows"][0]["priority"] == "P1"
