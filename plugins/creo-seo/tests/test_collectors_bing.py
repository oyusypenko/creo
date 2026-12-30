import json
from datetime import date

import pytest

from conftest import PLUGIN_ROOT
from creo_seo import collectors, fetch
from creo_seo.collectors import Unavailable, bing
from creo_seo.resolver import resolve

RAW = json.loads((PLUGIN_ROOT / "tests" / "data" / "collectors_bing.json").read_text())
START, END = date(2027, 1, 1), date(2027, 1, 10)
KEY = "fake-bing-key-0000"


def test_date_with_offset_is_the_local_date():
    assert bing.parse_bing_date("/Date(1798848000000-0800)/") == date(2027, 1, 1)
    assert bing.parse_bing_date("/Date(1798844400000+0100)/") == date(2027, 1, 2)
    assert bing.parse_bing_date("2027-01-03T00:00:00") == date(2027, 1, 3)
    assert bing.parse_bing_date("junk") is None


def test_performance_totals_come_from_the_traffic_series():
    env = bing.build_performance(RAW, START, END, {})
    assert collectors.validate_reading(env) == []
    assert env["summary"]["bing_clicks_7d"]["value"] == sum(range(4, 11))
    assert env["summary"]["bing_indexed"]["value"] == 95
    assert env["summary"]["bing_data_date"]["value"] == "2027-01-10"
    assert [r["position"] for r in env["rows"] if r["breakdown"] == "query"] == [4]


def test_missing_day_and_missing_fields_are_not_zero():
    raw = {"traffic": [i for n, i in enumerate(RAW["traffic"]) if n != 6], "crawl": None}
    env = bing.build_performance(raw, START, END, {})
    assert env["summary"]["bing_clicks_7d"]["value"] is None
    assert env["summary"]["bing_indexed"]["state"] == "not_read"


@pytest.fixture
def project(copy_fixture):
    return resolve(cwd=copy_fixture("content-locales"))


def answer(method, status=200):
    name = {"GetRankAndTrafficStats": "traffic", "GetQueryStats": "query",
            "GetPageStats": "page", "GetCrawlStats": "crawl"}[method]
    body = json.dumps({"d": RAW[name]}).encode()
    return fetch.Response("u", "u", status, {}, body, [], 0.0)


def test_pull_reads_the_key_from_a_key_file(monkeypatch, project, tmp_path):
    key_file = tmp_path / "bing.key"
    key_file.write_text(KEY + "\n")
    monkeypatch.setenv("BING_WEBMASTER_KEY_FILE", str(key_file))
    seen = []

    def fake(url, policy):
        seen.append(url)
        return answer(url.split("/json/")[1].split("?")[0])

    monkeypatch.setattr(fetch, "fetch", fake)
    env = bing.pull(project, start=START, end=END)
    assert collectors.validate_reading(env) == []
    assert all(KEY in url for url in seen) and KEY not in json.dumps(env)


def test_errors_never_show_the_key(monkeypatch, project, tmp_path):
    key_file = tmp_path / "bing.key"
    key_file.write_text(KEY)
    monkeypatch.setenv("BING_WEBMASTER_KEY_FILE", str(key_file))

    def refuse(url, policy):
        raise fetch.FetchError(f"request failed: {url} {KEY}")

    monkeypatch.setattr(fetch, "fetch", refuse)
    with pytest.raises(Unavailable) as caught:
        bing.pull(project, start=START, end=END)
    assert KEY not in str(caught.value)
    monkeypatch.setattr(fetch, "fetch", lambda url, policy: answer("GetQueryStats", 400))
    with pytest.raises(Unavailable, match="HTTP 400"):
        bing.pull(project, start=START, end=END)
