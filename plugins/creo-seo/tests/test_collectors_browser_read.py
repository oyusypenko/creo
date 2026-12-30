import copy
import json
import re

import pytest

from conftest import PLUGIN_ROOT
from creo_seo import collectors, minischema
from creo_seo.collectors import BadInput, browser_read
from creo_seo.resolver import resolve

RECORD = json.loads((PLUGIN_ROOT / "tests" / "data" / "collectors_browser_record.json").read_text())


@pytest.fixture
def project(copy_fixture):
    return resolve(cwd=copy_fixture("programmatic-recovery"))


def read(project, excluded=None, **changes):
    record = {**copy.deepcopy(RECORD), **changes}
    browser_read.check_record(record, record["capability"])
    env = browser_read.to_reading(project, record, excluded or {})
    assert collectors.validate_reading(env) == []
    return env


def test_the_documented_example_is_a_valid_record():
    text = (PLUGIN_ROOT / "reference/console-recipes/browser-read-record.md").read_text()
    example = json.loads(re.search(r"```json\n(.*?)```", text, re.S)[1])
    assert minischema.validate(example, minischema.load_schema("browser-read")) == []


def test_reading_is_labelled_browser(project):
    env = read(project)
    assert env["access"] == "browser" and browser_read.CAVEAT in env["caveats"]
    assert env["summary"]["google_clicks_7d"] == {"value": 41, "state": "measured"}
    assert env["summary"]["google_data_date"]["value"] == "2027-01-07"


def test_signed_out_means_every_value_not_read(project):
    env = read(project, signed_in=False)
    assert env["status"] == "unavailable" and env["rows"] == []
    assert {v["reason"] for v in env["summary"].values()} == {"signed out"}
    assert all(v["value"] is None for v in env["summary"].values())


def test_exactly_1000_rows_is_truncated(project):
    env = read(project, rows_seen=1000, rows_reported=None)
    assert env["status"] == "partial" and any("exactly 1000" in c for c in env["caveats"])


def test_totals_are_never_summed_from_rows(project):
    env = read(project, totals={})
    assert "google_clicks_7d" not in env["summary"]


def test_zero_needs_a_second_reading(project):
    zero = {"clicks": 0, "impressions": 5}
    env = read(project, totals=zero)
    assert env["summary"]["google_clicks_7d"] == {"value": None, "state": "not_read",
                                                  "reason": "zero or missing"}
    same = {"retrieved_at": "2027-01-11T08:00:00Z", "totals": {"clicks": 0}}
    assert read(project, totals=zero, second_reading=same)["summary"]["google_clicks_7d"]["value"] is None
    second = {"retrieved_at": "2027-01-11T09:00:00Z", "totals": {"clicks": 0}}
    env = read(project, totals=zero, second_reading=second)
    assert env["summary"]["google_clicks_7d"] == {"value": 0, "state": "measured"}


def test_a_seven_day_figure_needs_seven_covered_days(project):
    six = read(project, date_range={"from": "2027-01-02", "to": "2027-01-07"})
    assert "6 days" in six["summary"]["google_clicks_7d"]["reason"]
    late = read(project, data_through="2027-01-05")
    assert late["summary"]["google_clicks_7d"]["value"] is None


def test_excluded_day_is_removed_when_daily_rows_allow(project):
    rows = [{"breakdown": "date", "date": "2027-01-03", "clicks": 30, "impressions": 100}]
    env = read(project, excluded={"2027-01-03": "scraper"}, rows=rows)
    assert env["summary"]["google_clicks_7d"]["value"] == 11
    assert env["summary"]["google_clicks_7d"]["state"] == "estimated"
    env = read(project, excluded={"2027-01-03": "scraper"})
    assert env["summary"]["google_clicks_7d"]["state"] == "estimated"


def test_bad_records_are_refused():
    for changes in ({"signed_in": "yes"}, {"totals": {"visits": 1}}, {"capability": "links"}):
        with pytest.raises(BadInput):
            browser_read.check_record({**RECORD, **changes}, "search_performance")
    with pytest.raises(BadInput):
        browser_read.check_record({k: v for k, v in RECORD.items() if k != "rows"},
                                  "search_performance")


def index_record(**changes):
    return {**copy.deepcopy(RECORD), "capability": "index_totals", "report": "Manual actions",
            "rows": [], "totals": {"manual_actions": 0, "security_issues": 0}, **changes}


def read_index(project, record):
    browser_read.check_record(record, "index_totals")
    env = browser_read.to_reading(project, record, {})
    assert collectors.validate_reading(env) == []
    return env


def test_explicit_none_is_a_measured_zero(project):
    env = read_index(project, index_record(explicit_none=["manual_actions"]))
    assert env["summary"]["google_manual_actions"] == {"value": 0, "state": "measured"}
    assert env["summary"]["google_security_issues"]["reason"] == "zero or missing"
    only = read_index(project, index_record(totals={}, explicit_none=["security_issues"]))
    assert only["summary"]["google_security_issues"]["value"] == 0
    signed_out = read_index(project, index_record(explicit_none=["manual_actions"],
                                                  signed_in=False))
    assert signed_out["summary"]["google_manual_actions"]["value"] is None


@pytest.mark.parametrize("changes", [
    {"explicit_none": ["indexed"]},
    {"explicit_none": ["manual_actions"], "totals": {"manual_actions": 2}},
])
def test_explicit_none_is_only_for_issue_counts_at_zero(changes):
    with pytest.raises(BadInput):
        browser_read.check_record(index_record(**changes), "index_totals")


def test_connected_server_reading_is_labelled_mcp(project):
    project.contract.data["sources"]["search_performance"]["access"] = "mcp"
    env = read(project)
    assert env["access"] == "mcp" and browser_read.MCP_CAVEAT in env["caveats"]
    assert read(project, signed_in=False)["access"] == "mcp"


def test_links_keeps_the_table_and_takes_the_total_from_the_console_only(project):
    rows = [{"site": "a.example.org", "linking_pages": 4, "target_pages": 2},
            {"site": "b.example.org", "linking_pages": 1, "target_pages": 1}]
    changes = {"capability": "links", "date_range": None, "rows": rows}
    record = {**copy.deepcopy(RECORD), **changes, "totals": {"linking_domains": 37}}
    record["rows_seen"] = record["rows_reported"] = 2
    env = browser_read.to_reading(project, record, {})
    assert collectors.validate_reading(env) == []
    assert env["rows"][0] == {"domain": "a.example.org", "linking_pages": 4, "target_pages": 2}
    assert env["summary"]["linking_domains"]["value"] == 37
    env = browser_read.to_reading(project, {**record, "totals": {}}, {})
    assert "linking_domains" not in env["summary"] and len(env["rows"]) == 2
