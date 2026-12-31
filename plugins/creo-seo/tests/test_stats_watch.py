"""The daily check: each rule opens, stays clear, or says it does not know."""

from __future__ import annotations

import json
from datetime import date, timedelta

import pytest

from conftest import run_cli
from creo_seo.resolver import resolve
from creo_seo.stats import watch
from test_stats_reader import TODAY, TOKEN, point_at, samples, serve

LAST_WEEK = "2026-12-21"


class Traffic:
    """A funnel report computed from the query, with faults to switch on."""

    def __init__(self):
        self.quiet_from = None      # no sessions and no sign-ups from this day
        self.signups = 20           # per week and channel in the latest 7 days
        self.sessions = 70

    def __call__(self, query: dict) -> dict:
        start, end = date.fromisoformat(query["from"]), date.fromisoformat(query["to"])
        document = samples()["funnel"]
        document["query"] = {"from": query["from"], "to": query["to"], "grain": query["grain"],
                             "by": query["by"].split(",") if "by" in query else []}
        document["meta"].update(data_through=query["to"], suppressed_cells=0)
        if query["grain"] == "day":
            document["columns"] = ["period", "sessions", "engaged_sessions", "visitors", "signup",
                                   "trial", "paid"]
            days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
            document["rows"] = [[d.isoformat(), 100, 50, 80, 6, 0, 0] for d in days
                                if not self.quiet_from or d.isoformat() < self.quiet_from]
            return document
        latest = query["from"] == LAST_WEEK
        document["columns"] = ["period", "channel", "sessions", "engaged_sessions", "visitors",
                               "signup", "trial", "paid"]
        period = start.replace(day=1).isoformat()
        document["rows"] = [[period, channel, self.sessions if latest else 70, 30, 40,
                             self.signups if latest else 20, 0, 0]
                            for channel in ("organic_search", "ai_assistant")]
        return document


@pytest.fixture(autouse=True)
def engine_home(tmp_path, monkeypatch):
    monkeypatch.setenv("CREO_SEO_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("CREO_SEO_CREDENTIALS_FILE", raising=False)
    monkeypatch.setenv("GROWTH_STATS_TOKEN", TOKEN)


@pytest.fixture
def site(copy_fixture):
    documents = samples()
    documents["funnel"] = traffic = Traffic()
    crawlers = documents["crawlers"]
    crawlers["rows"][1][-1] = 0
    with serve(documents) as server:
        server.project = point_at(copy_fixture("content-locales"), server.origin)
        server.traffic = traffic
        yield server


def states(site) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for alert in watch.run(resolve(cwd=site.project), TODAY)["alerts"]:
        out.setdefault(alert["id"], []).append(alert["state"])
    return out


def snapshot(folder):
    return {p: p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def test_quiet_site_has_no_open_alert(site):
    found = states(site)
    assert found["tracking_broken"] == ["clear", "clear"]
    for rule in ("attribution_empty", "conversions_down", "ai_sessions_drop", "crawler_5xx_share"):
        assert found[rule] == ["clear"], rule
    assert found["money_page_not_indexable"] == ["not_checked"]


def test_conversions_down(site):
    site.traffic.signups = 6
    assert states(site)["conversions_down"] == ["open"]


def test_small_expected_numbers_do_not_alarm(site):
    site.traffic.signups = 20
    found = watch._drop_rule("x", None, [([{"channel": "ai_assistant", "n": 0}], "")]
                             + [([{"channel": "ai_assistant", "n": 6}], "")] * 8,
                             "n", ("ai_assistant",), 0.3, 5)
    assert found["state"] == "clear"


def test_suppressed_cells_alarm_only_when_even_the_upper_bound_is_low():
    base = [([{"channel": "ai_assistant", "n": 40}], "")] * 8
    hidden = ([{"channel": "ai_assistant", "n": "suppressed"}], "")
    assert watch._drop_rule("x", None, [hidden, *base], "n", ("ai_assistant",), 0.3, 5)["state"] == "open"
    missing = ([{"channel": "ai_assistant", "n": None}], "")
    assert watch._drop_rule("x", None, [missing, *base], "n", ("ai_assistant",), 0.3, 5)["state"] == "unknown"


def test_ai_sessions_drop(site):
    site.traffic.sessions = 20
    assert states(site)["ai_sessions_drop"] == ["open"]


def test_tracking_stops(site):
    site.traffic.quiet_from = "2026-12-23"
    assert states(site)["tracking_broken"] == ["open", "open"]


def test_source_error_and_empty_attribution(site):
    health = site.documents["health"]
    health["sources"][0]["status"] = "error"
    health["coverage"]["signups_with_first_touch"] = {"numerator": 60, "denominator": 100}
    found = states(site)
    assert "open" in found["tracking_broken"] and found["attribution_empty"] == ["open"]


def test_crawler_errors(site):
    site.documents["crawlers"]["rows"][1][-1] = 100
    assert states(site)["crawler_5xx_share"] == ["open"]


def test_unreadable_is_unknown_not_clear(site):
    site.status = 500
    found = states(site)
    assert all(set(v) <= {"unknown", "not_checked"} for v in found.values()), found
    assert run_cli(["stats", "watch", "--today", TODAY], cwd=site.project)[0] == 3


def test_cli_exit_codes_and_read_only(site):
    before = snapshot(site.project)
    code, out, err = run_cli(["--json", "stats", "watch", "--today", TODAY], cwd=site.project)
    assert code == 0 and json.loads(out)["today"] == TODAY and TOKEN not in out + err
    site.traffic.signups = 6
    code, out, _ = run_cli(["stats", "watch", "--today", TODAY], cwd=site.project)
    assert code == 1 and "open" in out
    assert snapshot(site.project) == before


def test_a_funnel_adapter_is_not_asked_for_other_reports(copy_fixture, monkeypatch):
    root = copy_fixture("programmatic-recovery")
    asked = []
    monkeypatch.setattr(watch.reader, "read_report",
                        lambda resolved, report, window, **kw: asked.append(report)
                        or watch.reader.unavailable(report, window, "off", "command"))
    alerts = {a["id"]: a for a in watch.run(resolve(cwd=root), TODAY)["alerts"]}
    assert set(asked) == {"funnel"}
    assert alerts["crawler_5xx_share"]["state"] == "not_checked"
    assert "serves only the funnel" in alerts["crawler_5xx_share"]["detail"]
