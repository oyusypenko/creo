"""Alarms: open, clear, and unknown when a value was not read."""

from __future__ import annotations

import pytest

from creo_seo import alarms, envelope, resolver
from conftest import fixture_path


@pytest.fixture(scope="module")
def resolved():
    return resolver.resolve(cwd=fixture_path("programmatic-recovery"))


def states(resolved, row, previous=None, readings=None):
    return {a["id"]: a["state"] for a in alarms.evaluate(resolved, row, previous, readings or {})}


def env(port, rows, **extra):
    return envelope.make(port, rows, source="test", access="command", **extra)


def test_nothing_read_is_unknown_for_every_alarm(resolved):
    found = states(resolved, {"google_indexed": "", "listed.parts": ""}, None)
    assert list(found) == list(alarms.ALARM_IDS)
    assert set(found.values()) == {"unknown"}


@pytest.mark.parametrize("now,expected", [("840", "open"), ("860", "clear"), ("", "unknown"),
                                          ("0", "open")])
def test_indexed_drop(resolved, now, expected):
    found = states(resolved, {"google_indexed": now}, {"google_indexed": "1000"})
    assert found["indexed_drop_week"] == expected


def test_sitemap_move_and_ai_sessions(resolved):
    previous = {"listed.parts": "1000", "listed.brands": "20", "sessions_ai_7d": "40"}
    found = states(resolved, {"listed.parts": "1000", "listed.brands": "25",
                              "sessions_ai_7d": "20"}, previous)
    assert found["sitemap_move"] == "open" and found["ai_sessions_drop"] == "open"
    found = states(resolved, {"listed.parts": "1050", "sessions_ai_7d": "39"}, previous)
    assert found["sitemap_move"] == "clear" and found["ai_sessions_drop"] == "clear"


def test_console_counts(resolved):
    found = states(resolved, {"google_manual_actions": "1", "google_security_issues": "0"})
    assert (found["manual_action"], found["security_issue"]) == ("open", "clear")


@pytest.mark.parametrize("errors,expected", [(20, "open"), (5, "clear")])
def test_crawler_share(resolved, errors, expected):
    rows = [{"bot": "b", "status_class": "2xx", "hits": 1000},
            {"bot": "b", "status_class": "5xx", "hits": errors},
            {"bot": "b", "status_class": "5xx", "hits": 900, "verification": "failed"}]
    found = states(resolved, {}, None, {"crawler_logs": env("crawler_logs", rows)})
    assert found["crawler_5xx_share"] == expected


@pytest.mark.parametrize("rows,extra,expected", [
    ([{"check": "a", "status": "fail"}], {}, "open"),
    ([{"check": "a", "status": "pass"}], {}, "clear"),
    ([{"check": "a", "status": "pass"}], {"status": "partial"}, "unknown"),
    ([], {"status": "unavailable", "reason": "timeout"}, "unknown"),
])
def test_live_check(resolved, rows, extra, expected):
    found = states(resolved, {}, None, {"live_check": env("live_check", rows, **extra)})
    assert found["live_check_failed"] == expected


@pytest.mark.parametrize("now,expected", [("6", "open"), ("8", "clear"), ("", "unknown")])
def test_conversions_drop(resolved, monkeypatch, now, expected):
    monkeypatch.setattr(alarms.run_record, "declared", lambda contract, capability: True)
    found = states(resolved, {"conversions_7d": now}, {"conversions_7d": "10"})
    assert found["conversions_drop"] == expected
    assert states(resolved, {"conversions_7d": "6"}, None)["conversions_drop"] == "unknown"


def test_conversions_drop_needs_the_outcomes_capability(resolved, monkeypatch):
    monkeypatch.setattr(alarms.run_record, "declared", lambda contract, capability: False)
    found = states(resolved, {"conversions_7d": "1"}, {"conversions_7d": "10"})
    assert found["conversions_drop"] == "unknown"
