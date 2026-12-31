import json
from datetime import date

import pytest

from conftest import PLUGIN_ROOT
from creo_seo import collectors, fetch
from creo_seo.collectors import Unavailable, search_status
from creo_seo.resolver import resolve

FEED = (PLUGIN_ROOT / "tests" / "data" / "collectors_search_status.json").read_bytes()


def test_ranking_updates_with_open_end():
    env = search_status.build(json.loads(FEED))
    assert collectors.validate_reading(env) == []
    assert [(r["start"], r["end"]) for r in env["rows"]] == [
        ("2027-01-03", None), ("2026-11-02", "2026-11-20")]
    assert len(search_status.build(json.loads(FEED), date(2026, 12, 1))["rows"]) == 1


def test_changed_format_is_reported_not_empty():
    for data in ({"incidents": []}, [{"when": "x"}]):
        with pytest.raises(Unavailable):
            search_status.parse(data)


def test_pull_allows_the_feed_host(monkeypatch, copy_fixture):
    seen = []

    def fake(url, policy):
        seen.append((url, policy.is_allowed(search_status.FEED_HOST)))
        return fetch.Response(url, url, 200, {}, FEED, [], 0.0)

    monkeypatch.setattr(fetch, "fetch", fake)
    env = search_status.pull(resolve(cwd=copy_fixture("content-locales")))
    assert env["rows"] and seen == [(search_status.FEED_URL, True)]
