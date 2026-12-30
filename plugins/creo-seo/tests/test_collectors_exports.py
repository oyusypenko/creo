import shutil
import zipfile

import pytest

from conftest import PLUGIN_ROOT
from creo_seo import collectors
from creo_seo.collectors import BadInput, exports

DATA = PLUGIN_ROOT / "tests" / "data"


def build(capability, *names, excluded=None):
    paths = [DATA / f"collectors_export_{n}.csv" for n in names]
    env = exports.build(capability, exports.read_tables(paths), excluded or {})
    assert collectors.validate_reading(env) == []
    return env


def test_zip_export_totals_from_the_daily_series(tmp_path):
    path = tmp_path / "search_performance.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.write(DATA / "collectors_export_chart.csv", "Chart.csv")
        archive.write(DATA / "collectors_export_pages.csv", "Pages.csv")
    env = exports.build("search_performance", exports.read_tables([path]), {})
    assert collectors.validate_reading(env) == []
    assert env["access"] == "csv"
    assert env["summary"]["google_clicks_7d"]["value"] == sum(range(4, 11))
    unavailable = [r for r in env["rows"] if r.get("page", "").endswith("/b")]
    assert unavailable[0]["impressions"] is None


def test_table_without_daily_series_gives_no_total():
    env = build("search_performance", "pages")
    assert env["summary"]["google_clicks_7d"]["state"] == "not_read"


def test_row_cap_and_zero_total(tmp_path):
    capped = tmp_path / "pages.csv"
    capped.write_text("Top pages,Clicks,Impressions\n" + "u,1,2\n" * 1000)
    env = exports.build("search_performance", exports.read_tables([capped]), {})
    assert env["status"] == "partial" and any("truncated" in c for c in env["caveats"])
    zero = tmp_path / "chart.csv"
    zero.write_text("Date,Clicks,Impressions\n" + "".join(f"2027-01-0{n},0,0\n" for n in range(1, 8)))
    env = exports.build("search_performance", exports.read_tables([zero]), {})
    assert env["summary"]["google_clicks_7d"] == {"value": None, "state": "not_read",
                                                 "reason": "zero or missing"}


def test_bing_ai_and_index_and_excluded():
    assert build("bing_ai_performance", "bing_ai")["summary"]["bing_ai_citations_7d"]["value"] == 28
    assert build("index_totals", "index")["summary"]["google_indexed"]["value"] == 905
    env = build("bing_performance", "chart", excluded={"2027-01-10": "scraper"})
    assert env["summary"]["bing_clicks_7d"]["state"] == "estimated"


def test_outcomes_file_and_bad_files(tmp_path):
    path = tmp_path / "outcomes.csv"
    path.write_text("period,channel,sessions,signup\n2027-01-01,ai_assistant,5,suppressed\n")
    env = exports.build("outcomes", exports.read_tables([path]), {})
    assert collectors.validate_reading(env) == [] and env["rows"][0]["signup"] == "suppressed"
    for name, text in (("a.xlsx", "x"), ("a.zip", "not a zip"), ("a.csv", "")):
        bad = tmp_path / name
        bad.write_text(text)
        with pytest.raises(BadInput):
            exports.build("search_performance", exports.read_tables([bad]), {})


def test_find_looks_in_the_run_folder_first(copy_fixture):
    from creo_seo.resolver import resolve
    contract = resolve(cwd=copy_fixture("content-locales")).contract
    run = contract.role_path("runs_dir") / "2027-01-11"
    assert exports.find(contract, run, "search_performance") == []
    run.mkdir()
    shutil.copy(DATA / "collectors_export_chart.csv", run / "search_performance-chart.csv")
    assert exports.find(contract, run, "search_performance") == [run / "search_performance-chart.csv"]


def test_links_export_table_and_total(tmp_path):
    table = tmp_path / "links.csv"
    table.write_text("Site,Linking pages,Target pages\na.example.org,\"1,204\",3\n")
    env = exports.build("links", exports.read_tables([table]), {})
    assert collectors.validate_reading(env) == []
    assert env["rows"] == [{"domain": "a.example.org", "linking_pages": 1204, "target_pages": 3}]
    assert env["summary"]["linking_domains"]["state"] == "not_read" and env["status"] == "partial"
    total = tmp_path / "links_total.csv"
    total.write_text("Linking domains\n37\n")
    env = exports.build("links", exports.read_tables([table, total]), {})
    assert env["summary"]["linking_domains"]["value"] == 37 and len(env["rows"]) == 1


@pytest.mark.parametrize("name, member, text, reason", [
    ("index_totals.csv", None, "Issue: Soft 404\nURL,Last crawled\nu1,2027-01-02\n", "Soft 404"),
    ("index_totals.csv", None, "Issue,Soft 404\nURL,Last crawled\nu1,2027-01-02\n", "Soft 404"),
    ("index_totals.zip", "Crawled - currently not indexed.csv", "URL,Last crawled\nu1,x\n",
     "Crawled - currently not indexed"),
    ("index_totals_not-found-404.csv", None, "URL,Last crawled\nu1,x\n", "Not found (404)"),
    ("index_totals.csv", None, "URL,Last crawled\nu1,x\n", None)])
def test_drilldown_urls_are_joined_to_their_reason(tmp_path, name, member, text, reason):
    path = tmp_path / name
    if member:
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr(member, text)
    else:
        path.write_text(text)
    env = exports.build("index_totals", exports.read_tables([path]), {})
    assert collectors.validate_reading(env) == []
    assert [(r["breakdown"], r["url"], r["reason"]) for r in env["rows"]] == [("url", "u1", reason)]
    assert any("reason not determined" in c for c in env["caveats"]) is (reason is None)


def test_drilldown_reason_from_the_metadata_table(tmp_path):
    path = tmp_path / "index_totals.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("Table.csv", "URL,Last crawled\nu1,2027-01-02\n")
        archive.writestr("Metadata.csv", "Property,Value\nIssue,Page with redirect\n")
    env = exports.build("index_totals", exports.read_tables([path]), {})
    assert env["rows"][0]["reason"] == "Page with redirect"
