"""The run record: column order, value states, append without rewriting."""

from __future__ import annotations

import json
import re

import pytest

from creo_seo import envelope, resolver, run_record, runstore
from creo_seo.contract import CAPABILITIES
from conftest import PLUGIN_ROOT, fixture_path

DATE = "2027-01-04"
FIXTURES = ("programmatic-recovery", "content-locales", "prelaunch")


@pytest.fixture
def resolved(copy_fixture):
    return resolver.resolve(cwd=copy_fixture("programmatic-recovery"))


def errors(problems):
    return [p for p in problems if p.level == "error"]


def read_value(column, value, state="measured", **extra):
    return {column: {"value": value, "state": state, **extra}}


def save(resolved, capability, summary, **extra):
    env = envelope.make(capability, [], source="test", access="browser", summary=summary, **extra)
    runstore.save_reading(resolved.contract, DATE, capability, env)


def minimal_row(resolved, **values):
    row = run_record.build_row(resolved.contract, DATE, resolved)
    row.update(values)
    return row


def test_standard_columns_match_the_specification():
    text = (PLUGIN_ROOT.parents[1] / "plugins/creo-seo/docs/PROJECT-CONTRACT.md").read_text()
    section = text.split("## 6. Run record")[1].split("## 7.")[0]
    expected = []
    for line in section.splitlines():
        match = re.match(r"\| (Run|Google|Bing|Outcomes|Trust|Change|Quality) \|(.*)\|$", line)
        if match:
            cell = re.sub(r"\([^()]*\)", "", match[2])
            expected += re.findall(r"`([a-z0-9_]+)`", cell)
    assert run_record.STANDARD_COLUMNS == expected
    template = (PLUGIN_ROOT / "templates/runs/weekly.csv").read_text().strip().split(",")
    assert run_record.STANDARD_COLUMNS == template


def test_column_table_names_known_capabilities():
    data = json.loads(run_record.COLUMNS_FILE.read_text())
    for column in data["columns"] + data["module_columns"]:
        assert set(column["capabilities"]) <= {*CAPABILITIES, "family_counts"}


@pytest.mark.parametrize("name", FIXTURES)
def test_fixture_records_are_valid(name):
    contract = resolver.resolve(cwd=fixture_path(name)).contract
    path = contract.role_path("run_record")
    # strict_latest=False: a fixture row may predate the rule for unread cells.
    assert errors(run_record.validate(path, contract, strict_latest=False)) == []


def test_module_columns(resolved):
    columns = run_record.module_columns(resolved.contract)
    assert columns[:2] == ["listed.parts", "listed.categories"]
    assert columns[-2:] == ["assistant_calls_7d", "assistant_error_share"]


@pytest.mark.parametrize("change,expected", [
    (lambda t: t.replace("run_date,engine_version", "engine_version,run_date"), "out of order"),
    (lambda t: t.replace(",notes,", ",notes,mine,", 1), "must start with x_"),
    (lambda t: t.replace("2026-12-28", "2026-12-21"), "unique and ascending"),
    (lambda t: t.replace("2026-12-28,2.0.0,recovery,2026-12-25,2026-12-25,full",
                         "2026-12-28,2.0.0,recovery,2026-12-25,2026-12-25,done"), "one of"),
])
def test_broken_records_are_reported(resolved, change, expected):
    path = resolved.contract.role_path("run_record")
    text = change(path.read_text())
    if "mine" in text:
        lines = text.splitlines()
        text = "\n".join([lines[0]] + [f"{line}," for line in lines[1:]]) + "\n"
    path.write_text(text)
    assert any(expected in p.message for p in errors(run_record.validate(path, resolved.contract)))


def test_unexplained_empty_cell_is_an_error_in_the_latest_row_only(resolved):
    path = resolved.contract.role_path("run_record")
    lines = path.read_text().splitlines()
    for number in (1, 6):
        lines[number] = lines[number].replace(",0,0,", ",,0,", 1)
    path.write_text("\n".join(lines) + "\n")
    problems = [p for p in run_record.validate(path, resolved.contract) if "declared" in p.message]
    assert [p.level for p in problems] == ["warning", "error"]


def test_build_row_merges_readings_and_names_what_was_not_read(resolved):
    save(resolved, "search_performance",
         {**read_value("google_clicks_7d", 90),
          **read_value("google_impressions_7d", None, "not_read", reason="signed out; retry")},
         data_through="2027-01-01")
    save(resolved, "index_totals", read_value("google_indexed", 800, "sampled", n=50))
    row = run_record.build_row(resolved.contract, DATE, resolved)
    assert row["google_clicks_7d"] == "90"
    assert row["google_data_date"] == "2027-01-01"
    assert row["google_impressions_7d"] == ""
    missing = run_record.parse_not_read(row["not_read"])
    assert missing["google_impressions_7d"] == "signed out, retry"
    assert missing["google_manual_actions"] == "the reading has no value for this column"
    assert missing["bing_clicks_7d"] == "no reading saved this run"
    # not declared: empty and not listed
    assert row["google_ai_clicks_7d"] == "" and "google_ai_clicks_7d" not in missing
    assert "linking_domains" not in missing
    assert "sampled: google_indexed" in row["notes"]
    assert row["change"] == "none"


@pytest.mark.parametrize("override", [
    {"value": 3, "state": "not_read", "reason": "x"},
    {"value": 3, "state": "unavailable"},
    {"value": None, "state": "not_read"},
    {"value": "many", "state": "measured"},
])
def test_overrides_that_break_the_value_rules_are_refused(resolved, override):
    with pytest.raises(run_record.RecordError):
        run_record.build_row(resolved.contract, DATE, resolved, {"google_indexed": override})


def test_new_project_column_needs_the_prefix(resolved):
    with pytest.raises(run_record.RecordError, match="x_"):
        run_record.build_row(resolved.contract, DATE, resolved, {"mine": 1})


def test_append_refuses_an_unexplained_declared_column(resolved):
    contract = resolved.contract
    path = contract.role_path("run_record")
    before = path.read_bytes()
    with pytest.raises(run_record.RecordError, match="google_clicks_7d"):
        run_record.append(path, minimal_row(resolved, not_read=""), contract)
    assert path.read_bytes() == before


def test_one_row_per_date(resolved):
    contract = resolved.contract
    path = contract.role_path("run_record")
    run_record.append(path, minimal_row(resolved), contract)
    with pytest.raises(run_record.RecordError, match="already exists"):
        run_record.append(path, minimal_row(resolved), contract)
    assert len(run_record.read(path)) == 7


@pytest.mark.parametrize("end", ["\n", "\r\n"])
def test_added_column_leaves_old_rows_as_they_were(resolved, end):
    contract = resolved.contract
    path = contract.role_path("run_record")
    text = path.read_text().replace("Guide links on category pages", '"Guide links, ""new"""')
    path.write_bytes(text.replace("\n", end).rstrip().encode())
    before = path.read_bytes().split(end.encode())
    row = run_record.build_row(contract, DATE, resolved, {"x_tickets": 4})
    run_record.append(path, row, contract)
    after = path.read_bytes().split(end.encode())
    assert after[0].startswith(before[0]) and after[0].endswith(b",x_tickets")
    for old, new in zip(before[1:], after[1:]):
        assert new.startswith(old) and set(new[len(old):]) <= {ord(",")}
    assert run_record.read(path)[-1]["x_tickets"] == "4"
    assert errors(run_record.validate(path, contract)) == []


def test_new_module_column_goes_to_the_end_of_its_group(resolved):
    contract = resolved.contract
    path = contract.role_path("run_record")
    run_record.append(path, run_record.build_row(contract, DATE, resolved, {"x_a": 1}), contract)
    old = run_record.read(path)
    row = run_record.build_row(contract, "2027-01-11", resolved, {"assistant_calls_7d": 7})
    run_record.append(path, row, contract)
    header = path.read_text().splitlines()[0].split(",")
    assert header[-2:] == ["assistant_calls_7d", "x_a"]
    for before, after in zip(old, run_record.read(path)):
        assert {k: v for k, v in after.items() if k != "assistant_calls_7d"} == before


def test_a_new_file_gets_the_standard_and_module_header(resolved):
    contract = resolved.contract
    path = contract.role_path("run_record")
    path.unlink()
    run_record.append(path, minimal_row(resolved), contract)
    header = path.read_text().splitlines()[0].split(",")
    assert header == run_record.STANDARD_COLUMNS + run_record.module_columns(contract)
