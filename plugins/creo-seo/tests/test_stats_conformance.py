"""Conformance levels and the rules a schema cannot express."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from conftest import run_cli
from creo_seo.stats import conformance

SAMPLES = Path(__file__).parent / "data" / "stats"
L1 = ("meta", "health", "funnel")
L2 = (*L1, "landing", "families", "crawlers", "assistant")


@pytest.fixture
def full():
    documents, problems = conformance.load_samples(SAMPLES / "L3")
    assert not problems
    return documents


def _codes(report: dict) -> set[str]:
    return {f["code"] for f in report["findings"] if f["level"] == "error"}


def _set(document: dict, row: int, column: str, value) -> None:
    document["rows"][row][document["columns"].index(column)] = value


def _add_column(document: dict, name: str, value) -> None:
    document["columns"].append(name)
    for row in document["rows"]:
        row.append(value)


def _at(documents: dict, names, level: str) -> dict:
    picked = {n: copy.deepcopy(documents[n]) for n in names}
    if "meta" in picked:
        picked["meta"]["level"] = level
    return picked


def test_level_l0_command_adapter():
    report = conformance.check(SAMPLES / "L0")
    assert report["level"] == "L0" and report["next_level"] == "L1"
    assert not _codes(report) and report["why_not_next"]


def test_level_l0_panel_report_alone(full):
    assert conformance.check({"funnel": full["funnel"]})["level"] == "L0"


@pytest.mark.parametrize("names,level", [(L1, "L1"), (L2, "L2")])
def test_levels_l1_and_l2(full, names, level):
    report = conformance.check(_at(full, names, level))
    assert report["level"] == level, report["why_not_next"]
    assert not _codes(report) and report["why_not_next"]


def test_level_l3(full):
    report = conformance.check(full)
    assert report["level"] == "L3" and report["next_level"] is None and not _codes(report)


def test_nothing_provided():
    report = conformance.check({})
    assert report["level"] is None and report["next_level"] == "L0"
    assert report["why_not_next"] == ["funnel: not provided"]


def test_stated_level_above_reached(full):
    report = conformance.check(_at(full, L1, "L3"))
    assert report["level"] == "L1" and "stated_level" in _codes(report)


def test_rate_without_counts_is_rejected(full):
    _add_column(full["funnel"], "signup_rate", 0.03)
    report = conformance.check(full)
    assert report["level"] is None and "rate_without_counts" in _codes(report)


def test_rate_with_both_counts_is_only_a_warning(full):
    for name in ("x_rate", "x_rate_numerator", "x_rate_denominator"):
        _add_column(full["funnel"], name, 10)
    report = conformance.check(full)
    assert report["level"] == "L3"
    assert any(f["code"] == "rate" and f["level"] == "warning" for f in report["findings"])


def test_counts_are_required(full):
    index = full["funnel"]["columns"].index("sessions")
    del full["funnel"]["columns"][index]
    for row in full["funnel"]["rows"]:
        del row[index]
    assert "counts_missing" in _codes(conformance.check(full))


def test_unsuppressed_small_cell_is_rejected(full):
    _set(full["funnel"], 0, "signup", 3)
    report = conformance.check(full)
    assert report["level"] is None and "small_cell" in _codes(report)


def test_floor_follows_meta_min_group(full):
    full["meta"]["min_group"] = 10
    assert "small_cell" in _codes(conformance.check(full))


def test_money_of_a_hidden_group_is_hidden(full):
    _set(full["revenue"], 1, "revenue", 500)
    _add = full["revenue"]["meta"]
    _add["suppressed_cells"] -= 1
    report = conformance.check(full)
    assert report["level"] == "L2" and "small_cell" in _codes(report)


@pytest.mark.parametrize("value", [0, None, "suppressed"])
def test_zero_missing_and_suppressed_are_accepted_and_distinct(full, value):
    _set(full["funnel"], 2, "paid", value)
    full["funnel"]["meta"]["suppressed_cells"] += value == "suppressed"
    assert conformance.check(full)["level"] == "L3"


@pytest.mark.parametrize("value", ["", "0", "<5", -1, 2.5, True])
def test_other_cell_values_are_rejected(full, value):
    _set(full["funnel"], 2, "paid", value)
    assert "cell" in _codes(conformance.check(full))


def test_suppressed_count_must_match(full):
    full["funnel"]["meta"]["suppressed_cells"] = 0
    assert "suppressed_count" in _codes(conformance.check(full))


def test_single_hidden_cell_warns(full):
    _set(full["funnel"], 0, "paid", "suppressed")
    full["funnel"]["meta"]["suppressed_cells"] += 1
    findings = conformance.check(full)["findings"]
    assert any(f["code"] == "complement" for f in findings)


@pytest.mark.parametrize("column", ["ai_total", "ai_citations", "ai_clicks", "mention_count_mentions"])
def test_ai_measurement_kinds_are_not_mixed(full, column):
    _add_column(full["funnel"], column, 7)
    assert "ai_mixed" in _codes(conformance.check(full))


@pytest.mark.parametrize("column,value", [("channel", "ai"), ("channel", "test")])
def test_channel_enumeration(full, column, value):
    _set(full["funnel"], 0, column, value)
    assert _codes(conformance.check(full)) & {"channel", "test_traffic"}


def test_ai_source_only_on_ai_assistant(full):
    _add_column(full["funnel"], "ai_source", "chatgpt")
    assert "channel" in _codes(conformance.check(full))


def test_window_and_time_zone(full):
    broken = copy.deepcopy(full)
    broken["funnel"]["meta"]["timezone"] = "Europe/Paris"
    assert "schema" in _codes(conformance.check(broken))
    broken = copy.deepcopy(full)
    del broken["funnel"]["query"]["from"]
    assert "schema" in _codes(conformance.check(broken))
    _set(full["funnel"], 0, "period", "2026-12-22")
    assert "window" in _codes(conformance.check(full))


def test_cohort_cannot_exceed_signups(full):
    _set(full["funnel"], 2, "trial", 50)
    assert "cohort" in _codes(conformance.check(full))


def test_personal_data_is_rejected(full):
    _add_column(full["funnel"], "email", None)
    assert "personal_data" in _codes(conformance.check(full))
    _set(full["landing"], 0, "path", "/u/someone@example.com")
    assert any(f["document"] == "landing" and f["code"] == "personal_data"
               for f in conformance.check(full)["findings"])


def test_health_coverage_needs_numerator_and_denominator(full):
    del full["health"]["coverage"]["signups_with_first_touch"]["denominator"]
    assert conformance.check(full)["level"] == "L0"


def test_annotation_label_limit(full):
    full["annotations"]["annotations"][0]["label"] = "x" * 121
    assert conformance.check(full)["level"] == "L2"


def test_cli_samples(tmp_path, full):
    code, out, _ = run_cli(["--json", "stats", "check", "--samples", str(SAMPLES / "L3")])
    assert code == 0 and json.loads(out)["level"] == "L3"
    _set(full["funnel"], 0, "signup", 2)
    for name, document in full.items():
        (tmp_path / f"{name}.json").write_text(json.dumps(document))
    code, out, _ = run_cli(["stats", "check", "--samples", str(tmp_path)])
    assert code == 1 and "minimum group size" in out
    assert run_cli(["stats", "check", "--samples", str(tmp_path / "missing")])[0] == 2
