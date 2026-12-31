"""Complete weeks only, family sums, run record fill-in and the weekly swing."""

import json
from datetime import date, timedelta

import pytest

from conftest import run_cli
from creo_seo import envelope, runstore
from creo_seo.collectors import add_excluded
from creo_seo.research import trends
from creo_seo.resolver import resolve

TODAY = date(2026, 12, 30)  # a Wednesday
PAGE = "https://www.example.com/parts/blue-bolt/"


@pytest.fixture
def contract(copy_fixture, monkeypatch, tmp_path):
    monkeypatch.setenv("CREO_SEO_HOME", str(tmp_path / "home"))
    project = copy_fixture("programmatic-recovery")
    return resolve(None, project).contract


def store(contract, run_date, first, last, clicks):
    rows = []
    day = first
    while day <= last:
        value = clicks(day)
        rows.append({"breakdown": "date", "date": day.isoformat(), "clicks": value,
                     "impressions": value * 10})
        rows.append({"breakdown": "page", "date": day.isoformat(), "page": PAGE, "clicks": 1,
                     "impressions": 5})
        day += timedelta(days=1)
    env = envelope.make("search_performance", rows, source="test", access="api")
    runstore.save_reading(contract, run_date, "search_performance", env)


def test_week_list_holds_only_finished_weeks():
    weeks = trends.week_list(TODAY, 2)
    assert weeks[-1] == (date(2026, 12, 21), date(2026, 12, 27))
    assert trends.week_list(date(2026, 12, 27), 1)[0][1] == date(2026, 12, 20)
    assert trends.week_list(date(2026, 12, 28), 1)[0][1] == date(2026, 12, 27)


def test_weeks_families_and_swing(contract):
    # 7 weeks, clicks 1 or 2 a day by week, plus two days of an unfinished week
    store(contract, "2026-12-30", date(2026, 11, 9), date(2026, 12, 29),
          lambda d: 1 + d.isocalendar()[1] % 2)
    result = trends.build(contract, TODAY, weeks=7)
    site, parts = result["rows"][0], result["rows"][1]
    assert [w["clicks"]["value"] for w in site["weeks"]] == [7, 14, 7, 14, 7, 14, 7]
    assert result["window"]["to"] == "2026-12-27" and result["status"] == "ok"
    assert site["swing"]["clicks"]["value"] == 0.75
    assert parts["family"] == "parts"
    assert parts["weeks"][-1]["clicks"] == envelope.value(
        7, "estimated", reason="sum of the reported page rows only (top rows)")
    guides = result["rows"][-1]
    assert guides["weeks"][-1]["clicks"]["state"] == "not_read"
    assert guides["swing"]["clicks"]["state"] == "unavailable"


def test_partial_week_is_not_read_and_record_fills_the_site(contract):
    store(contract, "2026-12-30", date(2026, 12, 23), date(2026, 12, 27), lambda d: 3)
    result = trends.build(contract, TODAY, weeks=4)
    last = result["rows"][0]["weeks"][-1]
    # the fixture record holds data dates on Fridays, so nothing fills the week
    assert last["clicks"]["state"] == "not_read" and last["clicks"]["value"] is None
    assert result["status"] == "unavailable"
    path = contract.role_path("run_record")
    path.write_text(path.read_text().replace("2026-12-25,2026-12-25", "2026-12-27,2026-12-27"))
    week = trends.build(contract, TODAY, weeks=4)["rows"][0]["weeks"][-1]
    assert week["clicks"]["value"] == 80 and week["source"] == "run record"


def test_excluded_day_breaks_the_swing(contract):
    store(contract, "2026-12-30", date(2026, 11, 9), date(2026, 12, 27), lambda d: 2)
    add_excluded(contract, ["2026-12-09"], "crawler burst", "2026-12-30")
    result = trends.build(contract, TODAY, weeks=7)
    weeks = result["rows"][0]["weeks"]
    assert weeks[4]["clicks"]["state"] == "estimated" and weeks[4]["clicks"]["value"] == 12
    assert result["rows"][0]["swing"]["clicks"]["state"] == "unavailable"


def test_command_writes_the_list_and_exits_3_without_data(contract):
    code, out, _ = run_cli(["--json", "research", "trends", "--today", "2026-12-30",
                            "--weeks", "3"], cwd=contract.root)
    assert code == 3 and json.loads(out)["result"]["reason"]
    assert (contract.root / "docs/seo/runs/2026-12-30/lists/trends.json").is_file()
