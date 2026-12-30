import sys
import types
from datetime import date

import pytest

from creo_seo import collectors
from creo_seo.collectors import Unavailable, adapters
from creo_seo.resolver import resolve

START, END = date(2027, 1, 4), date(2027, 1, 10)


@pytest.fixture
def recovery(copy_fixture):
    return resolve(cwd=copy_fixture("programmatic-recovery"))


def test_outcomes_adapter(recovery):
    env = adapters.run_command(recovery, "outcomes", start=START, end=END)
    assert collectors.validate_reading(env) == []
    assert env["port"] == "outcomes" and env["access"] == "command"
    assert env["summary"]["conversions_7d"]["value"] == 14
    assert env["summary"]["conversions_ai_7d"]["value"] == 8
    assert env["summary"]["sessions_organic_7d"]["value"] == 96


def test_analytics_falls_back_openly_and_other_windows_give_no_7d(recovery):
    env = adapters.run_command(recovery, "analytics", start=START, end=date(2027, 1, 20))
    assert collectors.validate_reading(env) == []
    assert any("adapters.outcomes" in c for c in env["caveats"])
    assert env["summary"]["sessions_ai_7d"]["state"] == "not_read"


def test_missing_channel_and_suppressed_are_not_zero():
    rows = [{"period": "2027-01-04", "channel": "organic_search", "sessions": "suppressed"}]
    summary = adapters.summarize("analytics", rows, START, END, None)
    assert [v["value"] for v in summary.values()] == [None, None]


def test_assistant_usage_share():
    rows = [{"day": "2027-01-05", "calls": 10, "errors": 1}]
    summary = adapters.summarize("assistant_usage", rows, START, END, None)
    assert summary["assistant_error_share"]["value"] == 0.1


def test_no_adapter(recovery):
    with pytest.raises(Unavailable, match="adapters.crawler_summary"):
        adapters.run_command(recovery, "crawler_logs", start=START, end=END)


def test_stats_reader_panel_document(monkeypatch, recovery):
    reader = types.ModuleType("creo_seo.stats.reader")
    reader.read_report = lambda resolved, report, window: {
        "columns": ["period", "channel", "sessions", "signup"],
        "rows": [["2027-01-04", "ai_assistant", 7, 2]], "meta": {"data_through": "2027-01-10"}}
    monkeypatch.setitem(sys.modules, "creo_seo.stats.reader", reader)
    env = adapters.run_stats(recovery, "outcomes", start=START, end=END)
    assert collectors.validate_reading(env) == []
    assert env["access"] == "stats" and env["summary"]["conversions_ai_7d"]["value"] == 2
    monkeypatch.setitem(sys.modules, "creo_seo.stats.reader", None)
    with pytest.raises(Unavailable, match="not available"):
        adapters.run_stats(recovery, "outcomes", start=START, end=END)


def test_stats_route_through_the_real_reader(monkeypatch, copy_fixture):
    """Without a token the reader answers unavailable; every column is not_read."""
    pytest.importorskip("creo_seo.stats.reader")
    monkeypatch.delenv("GROWTH_STATS_TOKEN", raising=False)
    monkeypatch.setenv("CREO_SEO_CREDENTIALS_FILE", "/nonexistent")
    resolved = resolve(cwd=copy_fixture("content-locales"))
    env = adapters.run_stats(resolved, "outcomes", start=START, end=END)
    assert collectors.validate_reading(env) == []
    assert env["status"] == "unavailable" and "GROWTH_STATS_TOKEN" in env["reason"]
    assert all(v["value"] is None for v in env["summary"].values())
