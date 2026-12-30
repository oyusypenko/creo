import json
import sys
from datetime import date

import pytest

from conftest import PLUGIN_ROOT
from creo_seo import collectors
from creo_seo.collectors import Unavailable, gsc
from creo_seo.resolver import resolve

DATA = PLUGIN_ROOT / "tests" / "data"
START, END = date(2027, 1, 1), date(2027, 1, 10)


def load(name):
    return json.loads((DATA / f"collectors_gsc_{name}.json").read_text())


def valid(env):
    assert collectors.validate_reading(env) == []
    return env


def test_performance_sums_seven_days_to_the_data_date():
    env = valid(gsc.build_performance(load("performance"), START, END, {}))
    assert env["data_through"] == "2027-01-10"
    assert env["summary"]["google_clicks_7d"] == {"value": sum(range(4, 11)), "state": "measured"}
    assert env["summary"]["google_data_date"]["value"] == "2027-01-10"
    assert {r["breakdown"] for r in env["rows"]} == {"date", "page", "branded", "non_branded"}


def test_excluded_day_is_left_out_and_marked():
    env = valid(gsc.build_performance(load("performance"), START, END, {"2027-01-09": "scraper"}))
    assert env["summary"]["google_clicks_7d"]["value"] == sum(range(4, 11)) - 9
    assert env["summary"]["google_clicks_7d"]["state"] == "estimated"
    assert any("2027-01-09 (scraper)" in c for c in env["caveats"])


def test_no_data_and_short_window_are_not_zero():
    empty = valid(gsc.build_performance({"date": []}, START, END, {}))
    assert empty["summary"]["google_clicks_7d"]["value"] is None
    short = valid(gsc.build_performance(load("performance"), date(2027, 1, 8), END, {}))
    assert short["summary"]["google_clicks_7d"]["state"] == "not_read"


def test_ai_data_date_comes_from_overall_report_and_has_no_position():
    env = valid(gsc.build_ai(load("ai"), START, END, {}))
    assert env["data_through"] == "2027-01-10"
    assert env["summary"]["google_ai_impressions_7d"]["value"] == 16
    assert all("position" not in r and "query" not in r for r in env["rows"])
    none = valid(gsc.build_ai({"anchor": load("ai")["anchor"], "date": []}, START, END, {}))
    assert none["summary"]["google_ai_clicks_7d"]["value"] is None


def test_sample_is_repeatable_and_inside_the_budget():
    urls = {"a": [f"https://example.org/a/{n}" for n in range(30)], "b": ["https://example.org/b"]}
    first = gsc.sample_urls(urls, 10, "2027-01-11", 2000)
    assert first == gsc.sample_urls(urls, 10, "2027-01-11", 2000)
    assert len(first["a"]) == 10 and len(first["b"]) == 1
    assert sum(map(len, gsc.sample_urls(urls, 10, "s", 6).values())) <= 6
    assert gsc.sample_urls(urls, 10, "s", 0) == {}


def test_inspection_stores_sample_size_and_failures():
    raw = load("inspection")
    env = valid(gsc.build_inspection(
        [("articles", "u1", raw["indexed"]), ("articles", "u2", raw["excluded"]),
         ("articles", "u3", "Search Console request failed: HTTP 500"),
         ("home", "u4", "HTTP 500")], {"articles": 40, "home": 1}))
    assert env["summary"]["indexed_sample.articles"] == {"value": 0.5, "state": "sampled", "n": 2}
    assert env["summary"]["indexed_sample.home"]["state"] == "not_read"
    assert env["status"] == "partial"


def test_sitemaps():
    env = valid(gsc.build_sitemaps(load("sitemaps")))
    assert env["rows"][0]["warnings"] == 2 and env["rows"][0]["submitted"] == 14


class FakeService:
    """Answers search analytics, inspection and sitemap calls from the recordings."""

    def __init__(self):
        self.bodies = []

    def searchanalytics(self):
        return self

    def urlInspection(self):
        return self

    def index(self):
        return self

    def sitemaps(self):
        return self

    def query(self, siteUrl, body):
        self.bodies.append(body)
        raw = load("ai" if body.get("scope") else "performance")
        key = "date" if body["dimensions"] in (["date"], ["hour"]) else "page"
        rows = [] if body["startRow"] else raw[key]
        return _Answer({"rows": rows})

    def inspect(self, body):
        return _Answer({"inspectionResult": load("inspection")["indexed"]})

    def list(self, siteUrl):
        return _Answer({"sitemap": load("sitemaps")})


class _Answer:
    def __init__(self, data):
        self.execute = lambda: data


@pytest.fixture
def project(copy_fixture):
    return resolve(cwd=copy_fixture("content-locales"))


@pytest.mark.parametrize("capability", ["search_performance", "search_ai_performance",
                                        "url_inspection", "sitemaps_status"])
def test_pull_each_capability(monkeypatch, project, tmp_path, capability):
    service = FakeService()
    monkeypatch.setattr(gsc, "build_service", lambda source: service)
    urls = tmp_path / "urls.txt"
    urls.write_text("https://www.example.org/\nhttps://www.example.org/articles/packing-light/\n")
    env = gsc.pull(project, capability, start=START, end=END, run_date="2027-01-11",
                   today="2027-01-11", urls_file=str(urls))
    valid(env)
    if capability == "url_inspection":
        quota = project.contract.role_path("runs_dir") / gsc.QUOTA_FILE
        assert json.loads(quota.read_text()) == {"2027-01-11": 2}
    if capability == "search_ai_performance":
        assert any(b.get("scope") == "generativeAi" for b in service.bodies)


def test_brand_terms_and_hourly(monkeypatch, project):
    service = FakeService()
    monkeypatch.setattr(gsc, "build_service", lambda source: service)
    project.contract.data["sources"]["search_performance"]["brand_terms"] = ["way.finder"]
    valid(gsc.pull(project, "search_performance", start=START, end=END, run_date="x", today="x"))
    filtered = [b for b in service.bodies if "dimensionFilterGroups" in b]
    assert filtered[0]["dimensionFilterGroups"][0]["filters"][0]["expression"] == r"(?i)(way\.finder)"
    env = valid(gsc.pull(project, "search_performance", start=START, end=END, run_date="x",
                         today="x", hourly=True))
    assert service.bodies[-1]["dataState"] == "hourly_all" and "summary" not in env


def test_missing_credential_and_library(monkeypatch, project):
    monkeypatch.delenv("GSC_KEY_FILE", raising=False)
    with pytest.raises(Unavailable, match="GSC_KEY_FILE is not set"):
        gsc.build_service({"credentials_env": "GSC_KEY_FILE"})
    monkeypatch.setenv("GSC_KEY_FILE", "/nonexistent/key.json")
    monkeypatch.setitem(sys.modules, "google.oauth2.service_account", None)
    with pytest.raises(Unavailable, match="pip install google-api-python-client"):
        gsc.build_service({"credentials_env": "GSC_KEY_FILE"})


def test_urls_come_from_the_sitemaps(monkeypatch, project):
    pytest.importorskip("creo_seo.sitemaps")
    from creo_seo import fetch

    def fake(url, policy):
        site = PLUGIN_ROOT / "fixtures" / "content-locales" / "site"
        path = site / url.rsplit("/", 1)[1]
        if not path.is_file():
            raise fetch.FetchError("absent")
        return fetch.Response(url, url, 200, {}, path.read_bytes(), [], 0.0)

    monkeypatch.setattr(fetch, "fetch", fake)
    grouped = gsc.known_urls(project.contract, None)
    assert grouped["articles"] and grouped["home"]


def test_inspection_inspects_the_same_urls_in_every_run(copy_fixture, monkeypatch):
    from creo_seo import families

    root = copy_fixture("programmatic-recovery")
    urls = [f"https://www.example.com/parts/p{n}/" for n in range(500)]
    monkeypatch.setattr(families, "listing", lambda contract, base=None: families.Listing(urls=urls))
    seen = []
    monkeypatch.setattr(gsc, "inspect", lambda service, site, url: seen.append(url) or {})
    resolved = resolve(cwd=root)
    runs = []
    for day in ("2027-01-04", "2027-01-11"):
        seen.clear()
        valid(gsc.pull_inspection(resolved, None, run_date=day, today=day, urls_file=None))
        runs.append(sorted(seen))
    assert runs[0] == runs[1] and runs[0]
